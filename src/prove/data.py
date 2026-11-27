"""Task-only inputs and explicit benchmark preparation. No gold is loaded here."""
import hashlib
import json
from pathlib import Path
import shutil


def sha256(path):
    with Path(path).open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def read_rows(path):
    text = Path(path).read_text(encoding='utf-8')
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        value = [json.loads(line) for line in text.splitlines() if line.strip()]
    return [value] if isinstance(value, dict) else value


def valid_id(value):
    if not isinstance(value, str) or not value or value in {'.', '..'} or '/' in value or '\\' in value:
        raise ValueError('Invalid database identifier')
    return value


def load_items(tasks, candidates=None):
    """Reject leaked metadata instead of silently dropping it from custom input."""
    rows = read_rows(tasks)
    if not rows:
        raise ValueError('No tasks')
    allowed = {'qid', 'db_id', 'question', 'context', 'candidate_sql'}
    seen = set()
    for row in rows:
        if set(row) - allowed or not {'qid', 'db_id', 'question'} <= row.keys():
            raise ValueError('Task inputs allow only qid/db_id/question/context/candidate_sql')
        if type(row['qid']) is not int or row['qid'] < 0 or row['qid'] in seen:
            raise ValueError('Duplicate or invalid qid')
        seen.add(row['qid'])
        valid_id(row['db_id'])
        if not isinstance(row['question'], str) or not row['question'].strip():
            raise ValueError('Question must be nonempty text')
        from prove.records import FORBIDDEN_CONTEXT
        context = row.setdefault('context', {})
        if not isinstance(context, dict) or any(not isinstance(k, str) or not isinstance(v, str)
                or k.casefold() in FORBIDDEN_CONTEXT for k, v in context.items()):
            raise ValueError('Invalid/evaluation context')
    if candidates:
        sqls = read_rows(candidates)
        by_id = {r['qid']: r for r in sqls}
        if len(by_id) != len(sqls) or set(by_id) != seen:
            raise ValueError('Candidates and tasks must have exactly the same unique qids')
        for row in rows:
            candidate = by_id[row['qid']]
            if set(candidate) - {'qid', 'db_id', 'question', 'candidate_sql'}:
                raise ValueError('Unexpected candidate fields')
            for key in ('db_id', 'question'):
                if key in candidate and candidate[key] != row[key]:
                    raise ValueError(f'Candidate {key} mismatch at qid {row["qid"]}')
            row['candidate_sql'] = candidate['candidate_sql']
    if any(not isinstance(r.get('candidate_sql'), str) for r in rows):
        raise ValueError('Every task needs candidate_sql')
    return rows


def benchmark(root, name):
    root = Path(root).resolve()
    path = root/'configs/benchmarks'/f'{valid_id(name)}.json'
    config = json.loads(path.read_text())
    return {k: root/v if k in {'tasks', 'candidates', 'db_root', 'gold', 'manifest'} else v
            for k, v in config.items()}


def check_data(config, deep=False):
    manifest = json.loads(Path(config['manifest']).read_text())
    items = load_items(config['tasks'], config['candidates'])
    if len(items) != manifest['count']:
        raise ValueError('Dataset count mismatch')
    if sha256(config['tasks']) != manifest['tasks_sha256'] or sha256(config['candidates']) != manifest['normalized_candidates_sha256']:
        raise ValueError('Frozen tasks or candidates changed')
    problems = []
    for db_id, entry in manifest['databases'].items():
        path = Path(config['db_root'])/entry['file']
        if not path.is_file():
            problems.append(f'{db_id}: missing {entry["file"]}')
        elif path.stat().st_size != entry['bytes'] or deep and sha256(path) != entry['sha256']:
            problems.append(f'{db_id}: database size/hash mismatch')
    return dict(dataset=config['dataset'], tasks=len(items), databases=len(manifest['databases']),
                ready=not problems, deep=deep, problems=problems)


def import_databases(config, source):
    """Copy verified independent files. Source is an extracted download directory."""
    source = Path(source).resolve()
    manifest = json.loads(Path(config['manifest']).read_text())
    copied = []
    for entry in manifest['databases'].values():
        for key in ('file', 'source_path'):
            relative = Path(entry[key])
            if relative.is_absolute() or '..' in relative.parts:
                raise ValueError('Database manifest contains an unsafe path')
        destination = Path(config['db_root'])/entry['file']
        if any(p.is_symlink() for p in [destination, *destination.parents] if p != Path('/')):
            raise ValueError('Database destination must be an independent file, not a symlink')
        if destination.is_file():
            if sha256(destination) != entry['sha256']:
                raise ValueError('Existing destination hash mismatch; will not overwrite')
            continue
        choices = [source/entry['source_path'], source/entry['file'],
                   source/'database'/entry['file'], source/'databases'/config['dialect']/entry['file']]
        matches = [p for p in choices if p.is_file()]
        if not matches:
            # Handles an additional publisher archive root without guessing by db_id.
            matches = list(source.rglob(Path(entry['file']).name))
        origin = next((p for p in matches if p.stat().st_size == entry['bytes'] and sha256(p) == entry['sha256']), None)
        if origin is None:
            raise ValueError(f'Cannot locate matching {entry["file"]}; see data/README.md')
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name+'.importing')
        if temporary.exists():
            raise ValueError('An import is already in progress')
        try:
            shutil.copyfile(origin, temporary)
            if sha256(temporary) != entry['sha256']:
                raise ValueError('Copied database hash mismatch')
            temporary.rename(destination)
        finally:
            temporary.unlink(missing_ok=True)
        copied.append(entry['file'])
    return dict(copied=copied, **check_data(config, deep=True))
