"""Exact ten configurations and counterbalanced order from COVER budget_matrix.py."""
from collections import Counter
import hashlib
import random

CONFIGS = ((3, 6, 30), (1, 6, 30), (2, 6, 30), (3, 4, 30),
           (3, 8, 30), (3, 6, 6), (3, 6, 10), (3, 6, 20),
           (1, 8, 30), (2, 8, 30))

def make_rows(inputs):
    if Counter(ds for ds, _ in inputs) != {'spider': 60, 'bird-sqlite': 60}:
        raise ValueError('Expected the frozen 60 questions per dataset')
    base = list(range(10))
    random.Random(20261122).shuffle(base)
    groups = {}
    for ds in ('spider', 'bird-sqlite'):
        keys = sorted((k for k in inputs if k[0] == ds),
                      key=lambda k: hashlib.sha256(f'BM1:{k[0]}:{k[1]}'.encode()).hexdigest())
        for rank, (_, qid) in enumerate(keys):
            order = base if (rank // 10) % 2 == 0 else list(reversed(base))
            rotation = rank % 10
            order = order[rotation:] + order[:rotation]
            groups[ds, rank] = []
            for position, index in enumerate(order):
                rounds, llm, db = CONFIGS[index]
                arm = f'r{rounds}_l{llm}_d{db}'
                groups[ds, rank].append(dict(
                    id=f'BM1:{ds}:{qid}:{arm}:r1', dataset=ds, qid=qid,
                    arm=arm, repeat=1, proposal_attempts=rounds, llm_cap=llm,
                    db_cap=db, position=position, question_rank=rank))
    return [row for rank in range(60) for ds in ('spider', 'bird-sqlite')
            for row in groups[ds, rank]]

