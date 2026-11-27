"""Small public API; model and database objects are injectable for local replay."""
from pathlib import Path

from prove.config import Settings, client_factory
from prove.database import Database
from prove.pipeline import repair
from prove.runtime.storage import record_for_output


def repair_sql(question, candidate_sql, database, *, context=None, settings=None, client=None):
    settings = settings or Settings()
    if client is None:
        client = client_factory(settings)()
    db = Database(Path(database), timeout=settings.query_timeout, row_limit=settings.row_limit,
                  max_calls=settings.max_db_calls, max_evidence_bytes=settings.max_evidence_bytes) if isinstance(database, (str, Path)) else database
    item = dict(qid=0, db_id=Path(database).stem if isinstance(database, (str, Path)) else 'custom',
                question=question, candidate_sql=candidate_sql, context=context or {})
    result = repair(item, db, client, max_rounds=settings.max_rounds)
    return record_for_output(result, settings.trace_mode)
