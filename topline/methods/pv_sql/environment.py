"""Per-case PV-SQL environment using the shared database budget.

An auxiliary metadata snapshot counts as one interface request, exactly as a
schema request in the experiment contract; its internal PRAGMAs are not separate
probe requests. EXPLAIN is a separate request. Neither cache crosses a case.
"""
from contextlib import closing
import sqlite3
import time

from prove.database import query
from .upstream.pvsql.db import DatabaseEnv


class DatabaseUnavailable(RuntimeError):
    def __init__(self, status):
        self.status = status
        super().__init__('PV-SQL database observation unavailable: '+status)


def _quoted(name):
    return '"'+name.replace('"','""')+'"'


class BudgetEnvironment(DatabaseEnv):
    def __init__(self, db):
        if db.dialect != 'sqlite':
            raise ValueError('PV-SQL reference adapter supports SQLite only')
        self.db = db
        self._metadata = None
        self._explain_cache = {}
        self.log = []

    def execute(self, sql):
        result = self.db.execute(sql)
        self.log.append(dict(kind='execute',sql=sql,status=result['status']))
        if result['status'] not in {'ok','error','rejected'}:
            raise DatabaseUnavailable(result['status'])
        if result['status'] == 'ok':
            return result.get('columns',[]), result.get('rows',[]), None
        return [], [], result.get('error',result['status'])

    def _read(self, operation, *, explain=None):
        # The shared protocol can precharge a real db.schema() request. The
        # metadata PRAGMAs below are then internal steps of that same snapshot
        # interface request, not a second request. Standalone calls pay here.
        precharged = explain is None and getattr(self.db, 'topline_metadata_precharged', False) is True
        if not precharged:
            if self.db.calls >= self.db.max_calls:
                raise DatabaseUnavailable('budget_exhausted')
            self.db.calls += 1
        started = time.monotonic()
        if not self.db.path.is_file():
            raise DatabaseUnavailable('infrastructure_error')
        if explain is not None:
            try:
                query(explain, 'sqlite')
            except Exception:
                return 'Only a single read query is allowed'
        try:
            with closing(sqlite3.connect(self.db.path.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as con:
                con.text_factory = lambda b:b.decode('utf-8',errors='ignore')
                con.execute('PRAGMA query_only=ON')
                allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
                def authorize(action, first, second, *unused):
                    if action == sqlite3.SQLITE_PRAGMA:
                        return sqlite3.SQLITE_OK if first in {'table_info','foreign_key_list'} and explain is None else sqlite3.SQLITE_DENY
                    if action == sqlite3.SQLITE_FUNCTION and str(second).lower() in {'load_extension','writefile','readfile'}:
                        return sqlite3.SQLITE_DENY
                    return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY
                con.set_authorizer(authorize)
                con.set_progress_handler(lambda:time.monotonic()-started >= self.db.timeout,1000)
                return operation(con)
        except sqlite3.Error as exc:
            if time.monotonic()-started >= self.db.timeout:
                raise DatabaseUnavailable('timeout') from None
            if explain is not None:
                return str(exc)
            raise DatabaseUnavailable('schema_error') from None

    def _snapshot(self):
        if self._metadata is None:
            def collect(con):
                tables = con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';").fetchall()
                snapshot=[]
                for (table,) in tables:
                    columns=con.execute('PRAGMA table_info('+_quoted(table)+')').fetchall()
                    keys=con.execute('PRAGMA foreign_key_list('+_quoted(table)+')').fetchall()
                    snapshot.append((table,columns,keys))
                return snapshot
            self._metadata=self._read(collect)
            self.log.append(dict(kind='schema_snapshot',status='ok',table_count=len(self._metadata),
                accounting='shared_precharged_schema_request' if getattr(self.db,'topline_metadata_precharged',False) is True else 'standalone_schema_request'))
        else:
            self.db.cache_hits += 1
        return self._metadata

    def schema_overview(self):
        lines=[]
        for table,info,keys in self._snapshot():
            columns=[r[1] for r in info]
            fks=[f'{r[3]} -> {r[2]}.{r[4]}' for r in keys]
            line=f'Table {table}: {columns}'
            if fks:line+=f' | FKs: {fks}'
            lines.append(line)
        return '\n'.join(lines)

    def get_foreign_keys(self):
        result={}
        for table,_,keys in self._snapshot():
            if keys:
                result[table]=[dict(from_table=table,from_column=r[3],to_table=r[2],to_column=r[4]) for r in keys]
        return result

    def explain_err(self, sql):
        if sql in self._explain_cache:
            self.db.cache_hits += 1
            return self._explain_cache[sql]
        def explain(con):
            con.execute('EXPLAIN QUERY PLAN '+sql.strip().rstrip(';')).fetchall()
            return None
        result=self._read(explain,explain=sql)
        self._explain_cache[sql]=result
        self.log.append(dict(kind='explain',sql=sql,status='ok' if result is None else 'error',error=result))
        return result

    def sample_values(self, table, column, limit=3):
        _, rows, error=self.execute(f'SELECT DISTINCT {_quoted(column)} FROM {_quoted(table)} WHERE {_quoted(column)} IS NOT NULL LIMIT {int(limit)}')
        if error:return []
        return [(r[0][:60]+'...' if isinstance(r[0],str) and len(r[0])>60 else r[0]) for r in rows]
