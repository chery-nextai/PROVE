"""Offline HTTP replay. This never sends a request to a model service."""
import io
import json

from prove.models import Client


class ReplayTransport:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def __call__(self, request, timeout):
        payload = json.loads(request.data)
        self.requests.append(payload)
        packet = json.loads(payload['messages'][1]['content'].split('\nJSON schema:\n')[0])
        try:
            answer = next(self.responses)
        except StopIteration:
            raise RuntimeError('Replay exhausted; the trajectory diverged') from None
        answer = answer(packet) if callable(answer) else answer
        return io.BytesIO(json.dumps(dict(choices=[dict(finish_reason='stop',
            message=dict(content=json.dumps(answer)))], usage=dict(prompt_tokens=0, completion_tokens=0))).encode())


def replay_client(responses, settings=None):
    from prove.config import Settings
    settings = settings or Settings()
    transport = ReplayTransport(responses)
    client = Client('https://offline.invalid/v1', 'offline-replay', '', transport=transport,
        max_calls=settings.max_llm_calls, timeout=settings.request_timeout,
        reasoning_effort=settings.reasoning_effort, enable_thinking=False, max_tokens=settings.max_tokens)
    client.offline_replay = True
    return client, transport
