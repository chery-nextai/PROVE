"""Parameter values and counterbalanced order extracted from COVER sensitivity_runtime.py."""
from dataclasses import asdict, dataclass, replace
from itertools import product
import hashlib
import random

@dataclass(frozen=True, order=True)
class Parameters:
    max_rounds: int = 3
    max_llm_calls: int = 6
    max_db_calls: int = 30
    max_tokens: int = 2048
    probe_cap: int = 2
    sample_rows: int = 5
    requirement_cap: int = 5

    def __post_init__(self):
        limits = dict(max_rounds=range(1, 7), max_llm_calls=[3, 4, 5, 6, 7, 8, 14],
            max_db_calls=range(2, 31), max_tokens=[256, 512, 1024, 2048, 4096],
            probe_cap=[1, 2, 4], sample_rows=[1, 3, 5, 10], requirement_cap=[1, 3, 5, 8])
        for key, value in asdict(self).items():
            if type(value) is not int or value not in limits[key]:
                raise ValueError('Unsupported sensitivity value: ' + key)

    @property
    def arm(self):
        return (f'r{self.max_rounds}_l{self.max_llm_calls}_d{self.max_db_calls}'
                f'_t{self.max_tokens}_p{self.probe_cap}_s{self.sample_rows}_k{self.requirement_cap}')


def configurations():
    baseline = Parameters(max_llm_calls=8)
    specs = set()
    for field, values in [
        ('max_llm_calls', range(3, 9)),
        ('max_db_calls', [2, 3, 4, 5, 6, 8, 9, 10, 12, 15, 20, 30]),
        ('max_tokens', [256, 512, 1024, 2048, 4096]),
        ('probe_cap', [1, 2, 4]), ('sample_rows', [1, 3, 5, 10]),
        ('requirement_cap', [1, 3, 5, 8])]:
        specs.update(replace(baseline, **{field: value}) for value in values)
    specs.update(replace(baseline, max_rounds=r, max_llm_calls=14) for r in range(1, 7))
    for calls, tokens in product([3, 6, 8], [512, 1024, 2048]):
        specs.add(replace(baseline, max_llm_calls=calls, max_tokens=tokens))
    for probes, db in product([1, 2, 4], [6, 10, 30]):
        specs.add(replace(baseline, probe_cap=probes, max_db_calls=db))
    for requirements, tokens in product([3, 5, 8], [512, 2048]):
        specs.add(replace(baseline, requirement_cap=requirements, max_tokens=tokens))
    for samples, probes in product([1, 5, 10], [1, 2, 4]):
        specs.add(replace(baseline, sample_rows=samples, probe_cap=probes))
    return sorted(specs)


def matrix_rows(inputs, configs):
    if len(inputs) != 120 or any(sum(ds == family for ds, _ in inputs) != 60
                                 for family in ('spider', 'bird-sqlite')):
        raise ValueError('Expected the frozen 60 questions per dataset')
    configs = sorted(configs)
    base = list(range(len(configs)))
    random.Random(20261123).shuffle(base)
    groups = {}
    for ds in ('spider', 'bird-sqlite'):
        keys = sorted((key for key in inputs if key[0] == ds),
                      key=lambda k: hashlib.sha256(f'SENS1:{k[0]}:{k[1]}'.encode()).hexdigest())
        for rank, (_, qid) in enumerate(keys):
            order = base if (rank // len(configs)) % 2 == 0 else list(reversed(base))
            rotation = rank % len(configs)
            order = order[rotation:] + order[:rotation]
            groups[ds, rank] = [dict(id=f'SENS1:{ds}:{qid}:{configs[i].arm}:r1',
                dataset=ds, qid=qid, arm=configs[i].arm, repeat=1, question_rank=rank,
                position=pos, parameters=asdict(configs[i])) for pos, i in enumerate(order)]
    return [row for rank in range(60) for ds in ('spider', 'bird-sqlite') for row in groups[ds, rank]]

