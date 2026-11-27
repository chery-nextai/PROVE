"""Replay the actual paper case against a prepared, independent SQLite database."""
import argparse
import json
from pathlib import Path

from prove.database import Database
from prove.pipeline import repair
from prove.replay import replay_client


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--case', type=Path, default=Path('trajectories/spider_885'))
    p.add_argument('--db-root', type=Path, default=Path('data/spider/database'))
    args = p.parse_args()
    item = json.loads((args.case/'item.json').read_text())
    client, transport = replay_client(json.loads((args.case/'responses.json').read_text()))
    db = Database(args.db_root/item['db_id']/(item['db_id']+'.sqlite'), max_calls=30)
    result = repair(item, db, client)
    expected = json.loads((args.case/'expected.json').read_text())
    actual = {k: result[k] for k in expected}
    if actual != expected:
        raise RuntimeError(f'Historical replay diverged: {actual}')
    print(json.dumps(dict(matched=True, network_requests=0, replayed_calls=len(transport.requests), **actual), indent=2))


if __name__ == '__main__':
    main()
