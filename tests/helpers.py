"""Local-only model transport shared by replay tests; no network fallback."""
import io
import json


class Remote:
    def __init__(self, answers):
        self.answers, self.requests = iter(answers), []
    def __call__(self, request, timeout):
        payload = json.loads(request.data)
        self.requests.append(payload)
        packet = json.loads(payload['messages'][1]['content'].split('\nJSON schema:\n')[0])
        answer = next(self.answers)
        answer = answer(packet) if callable(answer) else answer
        return io.BytesIO(json.dumps({'choices': [{'finish_reason': 'stop', 'message': {
            'content': json.dumps(answer)}}], 'usage': {'prompt_tokens': 7, 'completion_tokens': 3}}).encode())
