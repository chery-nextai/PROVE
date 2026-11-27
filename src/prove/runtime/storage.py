from pathlib import Path
import json
import os
import tempfile


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as handle:
        temporary = handle.name
        try:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            os.unlink(temporary)
            raise
    os.replace(temporary, path)


def native_value(value):
    """Exact JSON evidence for native drivers; do not round Decimal to float."""
    from decimal import Decimal
    from datetime import date, datetime, time, timedelta
    if isinstance(value,Decimal):return str(value)
    if isinstance(value,(date,datetime,time)):return value.isoformat()
    if isinstance(value,timedelta):return str(value)
    if isinstance(value,(bytes,bytearray,memoryview)):return {'blob_hex':bytes(value).hex()}
    raise TypeError('Unsupported evidence type: '+type(value).__name__)


def write_json(path, value):
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2, default=native_value) + '\n')


def write_jsonl(path, rows):
    write_text(path, ''.join(json.dumps(r, ensure_ascii=False, default=native_value) + '\n' for r in rows))


def read_jsonl(path, recover_tail=False):
    path = Path(path)
    if not path.exists():
        return []
    lines = path.read_text().splitlines()
    rows = []
    for index, line in enumerate(lines):
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            if not recover_tail or index != len(lines)-1:
                raise ValueError(f'Invalid JSONL record {index+1} in {path.name}') from exc
    return rows


def freeze_manifest(folder, manifest):
    folder = Path(folder)
    path = folder/'manifest.json'
    if path.exists():
        if json.loads(path.read_text()) != manifest:
            raise ValueError('Run manifest changed: use a new run directory')
    else:
        if folder.exists() and any(folder.iterdir()):
            raise ValueError('Run directory has artifacts but no manifest')
        write_json(path, manifest)


def record_for_output(record, trace_mode='full'):
    """Filter returned/persisted detail only; never change the repair loop's evidence."""
    if trace_mode not in ('full', 'off'):
        raise ValueError('trace_mode must be full or off')
    if trace_mode == 'full':
        return record
    return {key: value for key, value in record.items()
            if key not in {'trace', 'model_log', 'diagnosis'}}


