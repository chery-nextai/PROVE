"""Dataset, gold and prediction alignment; independent of the scoring backend."""
import json
from pathlib import Path
from contextlib import closing
import sqlite3

from prove.evaluation.vendor.spider_metrics import eval_hardness


def json_records(path):
    text = Path(path).read_text()
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        value = [json.loads(line) for line in text.splitlines() if line.strip()]
    if isinstance(value,dict) and any(key in value for key in ['qid','question_id','db_id']):
        return [value]
    return value


def qid_of(row, fallback=None):
    value = row.get('qid', row.get('question_id', fallback))
    if type(value) is not int or value < 0:
        raise ValueError('Expected non-negative integer qid/question_id')
    if 'qid' in row and 'question_id' in row and row['qid'] != row['question_id']:
        raise ValueError('Conflicting qid/question_id')
    return value


def valid_db_id(value):
    if not isinstance(value,str) or not value or Path(value).name != value or value in {'.','..'}:
        raise ValueError('Invalid db_id')
    return value


def load_dataset(path, family, qid_field='auto'):
    if qid_field not in {'auto', 'row_index'}:
        raise ValueError('qid_field must be auto or row_index')
    rows = json_records(path)
    if not isinstance(rows,list) or not rows:
        raise ValueError('Dataset must be a non-empty JSON array or JSONL records')
    result, seen = [], set()
    for i, row in enumerate(rows):
        qid = i if qid_field == 'row_index' else qid_of(row, i)
        sql = row.get('query', row.get('SQL'))
        if qid in seen or not isinstance(sql,str) or not sql.strip():
            raise ValueError('Duplicate qid or missing dataset gold SQL')
        seen.add(qid)
        difficulty = (eval_hardness(row['sql']) if row.get('sql') else 'unknown') if family=='spider' else row.get('difficulty','unknown')
        result.append(dict(qid=qid,db_id=valid_db_id(row['db_id']),question=row.get('question',''),
                           gold_sql=sql,difficulty=difficulty))
    return result


def align_records(rows, records):
    if not isinstance(rows,list) or not all(isinstance(r,dict) for r in rows):
        raise ValueError('Expected JSON/JSONL records')
    explicit = [('qid' in r or 'question_id' in r) for r in rows]
    if explicit and any(explicit) and not all(explicit):
        raise ValueError('Mixed explicit and positional qid records')
    expected = {r['qid']:r for r in records}
    result = {}
    if not any(explicit) and len(rows) != len(records):
        raise ValueError('Positional record count differs from dataset')
    for i,row in enumerate(rows):
        qid = qid_of(row, records[i]['qid'] if not any(explicit) else None)
        if qid not in expected or qid in result:
            raise ValueError('Duplicate or unknown qid')
        if 'db_id' in row and row['db_id'] != expected[qid]['db_id']:
            raise ValueError(f'db_id mismatch at qid {qid}')
        if 'question' in row and row['question'] != expected[qid]['question']:
            raise ValueError(f'question mismatch at qid {qid}')
        result[qid] = row
    if set(result) != set(expected):
        raise ValueError('Missing qid records; provide a complete input before selecting --limit')
    return result


def load_gold(path, records):
    if path is None:
        return {r['qid']:r['gold_sql'] for r in records}
    text = Path(path).read_text()
    if text.lstrip().startswith(('[','{')):
        rows = json_records(path)
        aligned = align_records(rows, records)
        if any('db_id' not in r for r in aligned.values()):
            raise ValueError('Gold JSON records require db_id')
        values = {qid:r.get('gold_sql',r.get('SQL',r.get('query'))) for qid,r in aligned.items()}
    else:
        lines = text.splitlines()
        if len(lines) != len(records):
            raise ValueError('Replacement gold count differs from dataset')
        values = {}
        for line,record in zip(lines,records):
            fields = line.rsplit('\t',1)
            if len(fields)!=2 or fields[1] != record['db_id']:
                raise ValueError(f"Gold db_id mismatch at qid {record['qid']}")
            values[record['qid']] = fields[0]
    if any(not isinstance(sql,str) or not sql.strip() for sql in values.values()):
        raise ValueError('Gold SQL must be a non-empty string')
    return values


def load_predictions(path, records):
    text = Path(path).read_text()
    if text.lstrip().startswith(('[','{')):
        rows = json_records(path)
        if isinstance(rows,dict):
            # Official BIRD prediction map; no hardcoded default database.
            converted = []
            for key,value in rows.items():
                if not isinstance(value,str):
                    raise ValueError('Prediction SQL must be a string')
                fields = value.split('\t----- bird -----\t')
                if len(fields)>2:
                    raise ValueError('Ambiguous BIRD prediction delimiter')
                row = dict(qid=int(key),candidate_sql=fields[0])
                if len(fields)==2:
                    row['db_id'] = fields[1]
                converted.append(row)
            rows = converted
    else:
        lines = text.splitlines()
        if len(lines)!=len(records):
            raise ValueError('Prediction count differs from dataset; retain empty SQL lines')
        rows = [dict(qid=r['qid'],candidate_sql=sql) for r,sql in zip(records,lines)]
    aligned = align_records(rows,records)
    result = {}
    for qid,row in aligned.items():
        candidate = row.get('candidate_sql',row.get('predicted_sql',row.get('SQL')))
        final = row.get('final_sql',candidate)
        if not isinstance(candidate,str) or not isinstance(final,str):
            raise ValueError('Candidate/final SQL must be strings (empty predictions are allowed)')
        result[qid] = dict(candidate_sql=candidate,final_sql=final)
    return result


def database_paths(root, db_id, suite=False):
    folder = Path(root)/valid_db_id(db_id)
    main = folder/(db_id+'.sqlite')
    if not main.is_file():
        raise ValueError(f'Database missing: {main}')
    if not suite:
        return [main]
    paths = sorted(folder.glob('*.sqlite'))
    if len(paths)<2:
        raise ValueError(f'Test suite requires multiple databases for {db_id}; refusing single-db fallback')
    expected = schema_signature(main)
    if any(schema_signature(path)!=expected for path in paths):
        raise ValueError(f'Test suite schema mismatch for {db_id}')
    return paths


def schema_signature(path):
    """Compare tables/columns/types, allowing generated indexes and data changes."""
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as con:
        names=[r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {name: [(r[1],r[2]) for r in con.execute('PRAGMA table_info("'+name.replace('"','""')+'")')]
                for name in names}
