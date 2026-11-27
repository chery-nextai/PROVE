"""Validated settings; credentials never become part of a run manifest."""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    max_rounds: int = 3
    max_llm_calls: int = 6
    max_db_calls: int = 30
    query_timeout: float = 5
    row_limit: int = 20000
    request_timeout: float = 120
    reasoning_effort: str = 'low'
    enable_thinking: bool = False
    max_tokens: int = 2048
    workers: int = 8
    max_evidence_bytes: int | None = None
    trace_mode: str = 'full'

    def __post_init__(self):
        import math
        if self.trace_mode not in ('full', 'off'):
            raise ValueError('trace_mode must be full or off')
        for name in ('max_rounds', 'max_llm_calls', 'max_db_calls',
                     'row_limit', 'max_tokens', 'workers'):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f'{name} must be a positive integer')
        for name in ('query_timeout', 'request_timeout'):
            value = getattr(self, name)
            if not isinstance(value, (float, int)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f'{name} must be finite and positive')
        if self.enable_thinking is not False:
            raise ValueError('PROVE repair uses enable_thinking=false')
        if self.workers > 32:
            raise ValueError('workers must be at most 32')
        if self.max_evidence_bytes is not None and (type(self.max_evidence_bytes) is not int or self.max_evidence_bytes < 1):
            raise ValueError('max_evidence_bytes must be null or a positive integer')

    @classmethod
    def load(cls, path=None):
        return cls(**json.loads(Path(path).read_text())) if path else cls()

    def public(self):
        return asdict(self)


def client_factory(settings):
    from prove.models import Client
    required = ('PROVE_BASE_URL', 'PROVE_MODEL')
    if any(not os.environ.get(k) for k in required):
        raise ValueError('Set PROVE_BASE_URL and PROVE_MODEL; see .env.example')
    return lambda: Client(os.environ['PROVE_BASE_URL'], os.environ['PROVE_MODEL'],
                          os.environ.get('PROVE_API_KEY', ''), max_calls=settings.max_llm_calls,
                          timeout=settings.request_timeout, reasoning_effort=settings.reasoning_effort,
                          enable_thinking=False, max_tokens=settings.max_tokens)
