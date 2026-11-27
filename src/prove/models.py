from pydantic import ValidationError
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import json
import time


class ModelBudgetExceeded(RuntimeError):
    pass


class ModelRequestFailed(RuntimeError):
    """Safe terminal request diagnosis; retries remain inside the original budget."""
    def __init__(self, kind, retryable=False):
        self.kind, self.retryable = kind, retryable
        super().__init__('Model request failed within retry budget: '+kind)


class Client:
    review_contract_version = 'layer-local-v2'
    def __init__(self, base_url, model, api_key, max_calls=6, timeout=60, transport=None, reasoning_effort=None, enable_thinking=None, max_tokens=None):
        parsed = urlsplit(base_url)
        if parsed.scheme not in {'http', 'https'} or not parsed.netloc or parsed.username or parsed.query:
            raise ValueError('Model base URL must be an HTTP(S) URL without credentials or query parameters')
        self.url = base_url.rstrip('/')
        if not self.url.endswith('/chat/completions'):
            self.url += '/chat/completions'
        self.model, self.api_key = model, api_key
        self.max_calls, self.timeout = max_calls, timeout
        self.transport = transport or urlopen
        self.reasoning_effort = reasoning_effort
        self.enable_thinking = enable_thinking
        self.max_tokens = max_tokens
        self.calls = 0
        self.tokens = {'prompt_tokens': 0, 'completion_tokens': 0}
        self.usage_missing_calls = 0
        self.log = []

    def ask_structured(self, prompt, system, schema):
        return schema.model_validate(self.ask(prompt, system, schema=schema), strict=True)

    def ask(self, prompt, system, schema=None):
        if self.calls >= self.max_calls:
            raise ModelBudgetExceeded('Model budget exhausted')
        payload = dict(model=self.model, temperature=0,
                               messages=[dict(role='system', content=system), dict(role='user', content=prompt)],
                               response_format={'type': 'json_object'})
        if schema is not None:
            contract = schema.model_json_schema()
            _strict_objects(contract)
            payload['response_format'] = {'type': 'json_schema', 'json_schema': {
                'name': schema.__name__, 'strict': True, 'schema': contract}}
            payload['messages'][1]['content'] += '\nJSON schema:\n' + json.dumps(contract)
            payload['messages'][0]['content'] += (
                '\nReturn the complete JSON contract. Keep explanations concise; '
                'report conclusions and evidence, without self-dialogue or repeated deliberation.')
        if self.reasoning_effort is not None:
            payload['reasoning_effort'] = self.reasoning_effort
        if self.enable_thinking is not None:
            payload['chat_template_kwargs'] = {'enable_thinking': self.enable_thinking}
        if self.max_tokens is not None:
            payload['max_tokens'] = self.max_tokens
        for _ in range(min(2, self.max_calls-self.calls)):
            self.calls += 1
            entry = {'request': self.calls, 'system': system, 'prompt': prompt, 'status': 'error',
                     'response_format': payload['response_format']['type']}
            if schema is not None:
                entry['schema'] = schema.__name__
            if len(payload['messages']) > 2:
                entry['retry_feedback'] = payload['messages'][-1]['content']
            self.log.append(entry)
            usage_known = False
            started = time.monotonic()
            try:
                request = Request(self.url, data=json.dumps(payload).encode(), headers={
                    'Content-Type': 'application/json', 'Authorization': 'Bearer ' + self.api_key})
                with self.transport(request, timeout=self.timeout) as response:
                    response_payload = json.load(response)
                usage = response_payload.get('usage') or {}
                usage_known = all(k in usage for k in self.tokens)
                for key in self.tokens:
                    self.tokens[key] += int(usage.get(key) or 0)
                choice = response_payload['choices'][0]
                entry['usage'] = usage
                entry['finish_reason'] = choice.get('finish_reason')
                entry['reasoning_content_chars'] = len(choice['message'].get('reasoning_content') or '')
                content = choice['message']['content']
                # Keep full_analysis successful responses for audit. Never log HTTP headers/errors.
                entry['response'] = content
                if entry['finish_reason'] == 'length':
                    raise OutputTruncated()
                if not isinstance(content, str):
                    raise InvalidJSONResponse()
                if content.startswith('```'):
                    content = '\n'.join(content.splitlines()[1:-1])
                answer = json.loads(content)
                if not isinstance(answer, dict):
                    raise InvalidJSONResponse()
                if schema is not None:
                    schema.model_validate(answer, strict=True)
                entry['status'] = 'ok'
                return answer
            except HTTPError as exc:
                entry.update(error='http_error', http_status=exc.code)
                # Authentication/configuration/unsupported schema must not be retried
                # as if they were transient model output failures.
                if 400 <= exc.code < 500 and exc.code not in {408, 429}:
                    break
            except (OutputTruncated, ValidationError, json.JSONDecodeError, InvalidJSONResponse) as exc:
                kind = ('output_truncated' if isinstance(exc, OutputTruncated) else
                        'schema_validation_error' if isinstance(exc, ValidationError) else 'invalid_json')
                entry['error'] = kind
                if isinstance(exc, ValidationError):
                    # No input values or arbitrary extra field names in diagnostic errors.
                    entry['validation_error_types'] = sorted({e['type'] for e in exc.errors()})
                    feedback = _validation_feedback(exc, answer)
                    if feedback:
                        entry['validation_feedback'] = feedback
                # HTTP calls are stateless: a correction needs the rejected answer
                # as assistant context, not just pointers to fields it cannot see.
                previous = ([dict(role='assistant', content=json.dumps(answer, ensure_ascii=False))]
                            if isinstance(exc, ValidationError) else [])
                payload['messages'] = payload['messages'][:2] + previous + [dict(role='user', content=(
                    f'Previous response failed: {kind}. Regenerate a COMPLETE JSON object '
                    'matching every field of the schema. Shorten all explanations; '
                    'do not omit required fields or truncate SQL.'
                    + ('\n' + entry['validation_feedback'] if 'validation_feedback' in entry else '')))]
            except (TimeoutError, URLError):
                entry['error'] = 'transport_error'
            except Exception:
                # Servers can echo credentials or URLs; never save exception messages.
                entry['error'] = 'response_or_transport_error'
            finally:
                entry['seconds'] = time.monotonic()-started
                if not usage_known:
                    self.usage_missing_calls += 1
        last = self.log[-1]
        kind = last.get('error', 'response_or_transport_error')
        retryable = kind=='transport_error' or (kind=='http_error' and (last.get('http_status',0)>=500 or last.get('http_status') in {408,429}))
        raise ModelRequestFailed(kind, retryable)


class InvalidJSONResponse(ValueError):
    """A completion must contain a JSON object."""


class OutputTruncated(ValueError):
    """A length-limited completion is incomplete even if JSON happens to parse."""


def _validation_feedback(error, answer):
    # Historical feedback branches apply to contracts absent from PROVE.
    return ''

def _strict_objects(node):
    """Require the whole typed contract, including nested/defaulted fields."""
    if isinstance(node, dict):
        if node.get('type') == 'object':
            node['additionalProperties'] = False
            node['required'] = list(node.get('properties', {}))
        for value in node.values():
            _strict_objects(value)
    elif isinstance(node, list):
        for value in node:
            _strict_objects(value)


def structured(client, prompt, system, schema):
    if hasattr(client, 'ask_structured'):
        return client.ask_structured(prompt, system, schema)
    # Offline replay adapters implement only ask; retain the same local contract.
    # Include the actual contract, rather than rely on JSON-object mode to
    # communicate field types and nesting. Retries remain charged by Client.
    contract = schema.model_json_schema()
    return schema.model_validate(client.ask(prompt+'\nJSON schema:\n'+json.dumps(contract), system), strict=True)
