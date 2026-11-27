"""Freeze candidate-only inputs before any inference; gold is evaluation-only."""
import json
from pathlib import Path
from prove.data import benchmark, check_data, load_items, sha256
from prove.runtime.storage import write_json, write_jsonl

DATASETS = ('spider', 'bird-sqlite')
METHODS = ('unchanged', 'efr', 'self_refine', 'maple', 'pv_sql', 'prove')


def sample_items(items, per_database=1):
    if type(per_database) is not int or per_database < 1:
        raise ValueError('per_database must be a positive integer')
    counts = {}
    selected = []
    for row in items:
        name = row['db_id']
        if counts.get(name, 0) < per_database:
            selected.append(row)
            counts[name] = counts.get(name, 0)+1
    return selected


def prepare(root, output, protocol='smoke'):
    root, output = Path(root).resolve(), Path(output).resolve()
    if protocol not in {'smoke','full'}:
        raise ValueError('Expected smoke or full protocol')
    # Validate both complete datasets before reserving an output directory.
    datasets = {}
    for name in DATASETS:
        config = benchmark(root, name)
        check = check_data(config, deep=True)
        if not check['ready']:
            raise ValueError('Dataset is not ready: '+name)
        items = load_items(config['tasks'],config['candidates'])
        if protocol == 'smoke':
            items = sample_items(items, 1 if name == 'spider' else 2)
        datasets[name] = dict(items=items,config=config,check=check)
    output.mkdir(parents=True,exist_ok=False)
    manifest = dict(protocol=protocol, selection='first per database in frozen order' if protocol=='smoke' else 'all frozen tasks',
                    online_gold=False, datasets={})
    for name, entry in datasets.items():
        config,items = entry['config'],entry['items']
        path = output/(name+'.jsonl')
        write_jsonl(path,items)
        manifest['datasets'][name] = dict(count=len(items),qids=[r['qid'] for r in items],
            db_ids=sorted({r['db_id'] for r in items}),selected_sha256=sha256(path),
            tasks_sha256=sha256(config['tasks']),candidates_sha256=sha256(config['candidates']),
            database_manifest_sha256=sha256(config['manifest']))
    write_json(output/'manifest.json',manifest)
    return manifest
