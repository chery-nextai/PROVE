"""Shared transport only: preserve upstream text prompts, account for every retry."""
import json
from http.client import HTTPException
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request

from prove.models import ModelBudgetExceeded, ModelRequestFailed


def ask_text(client, messages):
    """OpenAI-compatible raw text request, without imposing PROVE's JSON contracts.

    Uses the configured Client's transport, limits, usage and request ledger. No
    model decisions or semantic acceptance checks are shared with PROVE.
    """
    if client.calls >= client.max_calls:
        raise ModelBudgetExceeded('Model budget exhausted')
    payload = dict(model=client.model, temperature=0, messages=messages)
    if client.max_tokens is not None:
        payload['max_tokens'] = client.max_tokens
    if client.reasoning_effort is not None:
        payload['reasoning_effort'] = client.reasoning_effort
    if client.enable_thinking is not None:
        payload['chat_template_kwargs'] = {'enable_thinking': client.enable_thinking}
    last_kind = 'transport_error'
    for _ in range(min(2, client.max_calls-client.calls)):
        client.calls += 1
        entry = dict(request=client.calls, messages=messages, status='error', response_format='upstream_text')
        client.log.append(entry)
        known = False
        started = time.monotonic()
        retryable = True
        try:
            request = Request(client.url, data=json.dumps(payload).encode(), headers={
                'Content-Type':'application/json', 'Authorization':'Bearer '+client.api_key})
            with client.transport(request, timeout=client.timeout) as response:
                body = json.load(response)
            usage = body.get('usage') or {}
            known = all(k in usage for k in client.tokens)
            for key in client.tokens:
                client.tokens[key] += int(usage.get(key) or 0)
            choice = body['choices'][0]
            entry.update(usage=usage, finish_reason=choice.get('finish_reason'))
            content = choice['message']['content']
            if not isinstance(content, str) or not content.strip():
                raise ValueError('Empty model text')
            entry['response'] = content
            if choice.get('finish_reason') == 'length':
                last_kind = 'output_truncated'
                entry['error'] = last_kind
            else:
                entry['status'] = 'ok'
                return content
        except HTTPError as exc:
            last_kind = 'http_'+str(exc.code)
            retryable = exc.code in {408,409,429} or exc.code >= 500
            entry['error'] = last_kind
        except (URLError, TimeoutError, ConnectionError, OSError, HTTPException):
            last_kind = 'transport_error'
            entry['error'] = last_kind
        except (ValueError, KeyError, TypeError, IndexError):
            last_kind = 'invalid_response'
            entry['error'] = last_kind
        finally:
            entry['seconds'] = time.monotonic()-started
            if not known:
                client.usage_missing_calls += 1
        if not retryable:
            break
    raise ModelRequestFailed(last_kind, retryable=retryable)
