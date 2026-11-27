from contextlib import closing
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from sqlglot import exp
import json
import sqlglot
import sqlite3
import time
from prove.native_execute import execute as native_execute
from prove.runtime.storage import native_value
from prove.schema import Table, Column


def query(sql, dialect='sqlite'):
    """One read query only; disallow commands even when SQLite accepts them."""
    statements = sqlglot.parse(sql, read=dialect)
    if len(statements) != 1 or not isinstance(statements[0], exp.Query):
        raise ValueError('Expected one SELECT/compound read query')
    if statements[0].find(exp.Into) or statements[0].find(exp.Lock):
        raise ValueError('SELECT INTO is not allowed')
    return statements[0]


def public_result(result):
    """Bounded evidence; full_analysis rows remain local to the executing operation."""
    return {k: v for k, v in result.items() if k != 'rows'}


@dataclass
class Database:
    path: Path
    timeout: float = 5.0
    row_limit: int = 20000
    max_calls: int = 100000
    calls: int = 0
    cache_hits: int = 0
    _cache: dict = field(default_factory=dict, repr=False)
    dialect: str = 'sqlite'
    max_evidence_bytes: int | None = None

    def __post_init__(self):
        _validate_evidence_budget(self.max_evidence_bytes)

    @property
    def available(self):
        return self.path.is_file()

    def has_result(self, sql):
        return sql in self._cache and self._cache[sql]['status'] == 'ok'

    def execute(self, sql):
        if sql in self._cache:
            self.cache_hits += 1
            return deepcopy(self._cache[sql])
        result = self._execute(sql)
        if result['status'] == 'ok' and self.max_evidence_bytes is not None:
            # Budget the UTF-8 JSON sample that would enter prompts/artifacts.
            # Reject the whole observation; never present a prefix as complete.
            encoder = json.JSONEncoder(ensure_ascii=False, default=native_value)
            size = 0
            for chunk in encoder.iterencode(result.get('sample', [])):
                size += len(chunk.encode('utf-8'))
                if size > self.max_evidence_bytes:
                    result = dict(status='evidence_byte_limit', sample=[], evidence_complete=False,
                                  max_evidence_bytes=self.max_evidence_bytes,
                                  reason='Execution sample exceeds configured UTF-8 JSON evidence budget')
                    break
        if result['status'] in {'ok', 'error', 'rejected', 'evidence_byte_limit'}:
            self._cache[sql] = deepcopy(result)
        return result

    def _execute(self, sql):
        if self.calls >= self.max_calls:
            return {'status': 'budget_exhausted', 'sample': []}
        self.calls += 1
        started = time.monotonic()
        try:
            query(sql, self.dialect)
        except (ValueError, sqlglot.errors.SqlglotError):
            return {'status': 'rejected', 'error': 'Only a single read query is allowed', 'sample': []}
        if not self.path.is_file():
            return {'status': 'infrastructure_error', 'error': 'Database file missing', 'sample': []}
        try:
            with closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=ro&immutable=1', uri=True)) as con:
                # Match upstream Spider executor for legacy non-UTF8 TEXT bytes.
                con.text_factory = lambda b: b.decode('utf-8', errors='ignore')
                con.execute('PRAGMA query_only=ON')
                allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
                def authorize(action, first, second, *unused):
                    if action == sqlite3.SQLITE_FUNCTION and str(second).lower() in {'load_extension', 'writefile', 'readfile'}:
                        return sqlite3.SQLITE_DENY
                    return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY
                con.set_authorizer(authorize)
                con.set_progress_handler(lambda: time.monotonic() - started >= self.timeout, 1000)
                cursor = con.execute(sql)
                rows = cursor.fetchmany(self.row_limit + 1)
                if len(rows) > self.row_limit:
                    return {'status': 'row_limit', 'sample': [], 'row_limit': self.row_limit}
                # Database values remain typed for comparison; samples are JSON-safe.
                def cell(v):
                    return {'blob_hex': v.hex()} if isinstance(v, bytes) else v
                return {'status': 'ok', 'rows': rows, 'row_count': len(rows),
                        'columns': [c[0] for c in cursor.description],
                        'sample': [[cell(v) for v in r] for r in rows[:5]],
                        'seconds': time.monotonic() - started}
        except sqlite3.Error as exc:
            return {'status': 'timeout' if time.monotonic() - started >= self.timeout else 'error',
                    'error': str(exc), 'sample': [], 'seconds': time.monotonic() - started}

    def schema(self):
        """Metadata reads count toward the database budget too."""
        result = self.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
        if result['status'] != 'ok':
            raise RuntimeError('Cannot read schema: ' + result['status'])
        return '\n\n'.join(row[0] for row in result['rows'] if row[0])


def auto_limit(sql: str, limit_rows: int, dialect='sqlite') -> str:
    """Inject LIMIT into a plain SELECT that has no LIMIT and no aggregation.

    Verification/probing queries only need row existence + a sample; LIMIT keeps them cheap.
    Aggregations (COUNT/SUM/...), GROUP BY, DISTINCT, compound queries and queries that
    already have a LIMIT are left untouched — limiting them would change semantics or be a no-op.
    """
    try:
        ast = sqlglot.parse_one(sql, read=dialect)
    except Exception:
        return sql
    if not isinstance(ast, exp.Select):
        return sql
    if ast.args.get("limit") is not None:
        return sql
    if ast.args.get("group"):
        return sql
    if ast.args.get("distinct"):
        return sql
    # only the TOP-LEVEL select expressions matter — an aggregate inside a
    # subquery (e.g. WHERE id IN (SELECT MAX(...))) should not block LIMIT.
    select = ast.find(exp.Select)
    if select is not None and any(
        isinstance(e, exp.AggFunc)
        or (isinstance(e, exp.Alias) and isinstance(e.this, exp.AggFunc))
        for e in select.expressions
    ):
        return sql
    if isinstance(ast, exp.Union) or ast.args.get("with"):
        return sql
    try:
        ast.limit(limit_rows, copy=False)
        return ast.sql(dialect=dialect, pretty=False)
    except Exception:
        return sql


def _validate_evidence_budget(value):
    if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 1):
        raise ValueError('max_evidence_bytes must be a positive integer or None')


class NativeDatabase(Database):
    def __init__(self,dialect,target,tables,*,executor=native_execute,timeout=5,row_limit=20000,max_calls=30,max_evidence_bytes=None):
        _validate_evidence_budget(max_evidence_bytes)
        if dialect not in {'mysql','postgresql'}:raise ValueError('Expected mysql or postgresql')
        self.dialect='postgres' if dialect=='postgresql' else dialect
        self.engine=dialect
        self._target=target
        self._tables=tables
        self._executor=executor
        self.timeout,self.row_limit,self.max_calls=timeout,row_limit,max_calls
        self.max_evidence_bytes=max_evidence_bytes
        self.calls=self.cache_hits=0
        self._cache={}
        self.path=None
        self._available=True

    def __repr__(self):
        return f'NativeDatabase(dialect={self.dialect!r}, calls={self.calls})'

    @property
    def available(self):return self._available

    def schema_metadata(self):return self._tables

    def _execute(self,sql):
        if self.calls>=self.max_calls:return dict(status='budget_exhausted',sample=[])
        self.calls+=1
        result=self._executor(self.engine,self._target,sql,self.timeout,self.row_limit)
        self._available=result['status']!='infrastructure_error'
        if result['status']=='ok':
            result['sample']=json.loads(json.dumps(result['rows'][:5],default=native_value))
        else:
            if result['status']=='row_limit':result['status']='row_limit'
            result.setdefault('sample',[])
        return result


def inspect_database(dialect,target):
    """Actual declared column/PK/FK metadata, once per database at preflight."""
    if dialect=='mysql':
        columns="""SELECT TABLE_NAME,COLUMN_NAME,COLUMN_TYPE,COLUMN_KEY='PRI'
          FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()
          ORDER BY TABLE_NAME,ORDINAL_POSITION"""
        foreign="""SELECT TABLE_NAME,COLUMN_NAME,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME,CONSTRAINT_NAME,ORDINAL_POSITION
          FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA=DATABASE()
          AND REFERENCED_TABLE_NAME IS NOT NULL ORDER BY TABLE_NAME,CONSTRAINT_NAME,ORDINAL_POSITION"""
    else:
        columns="""SELECT c.table_name,c.column_name,c.data_type,EXISTS(
          SELECT 1 FROM information_schema.table_constraints tc
          JOIN information_schema.key_column_usage k ON k.constraint_name=tc.constraint_name
          AND k.constraint_schema=tc.constraint_schema AND k.table_name=tc.table_name
          WHERE tc.constraint_type='PRIMARY KEY' AND tc.table_schema=c.table_schema
          AND tc.table_name=c.table_name AND k.column_name=c.column_name)
          FROM information_schema.columns c WHERE c.table_schema='public'
          ORDER BY c.table_name,c.ordinal_position"""
        foreign="""SELECT src.relname,sc.attname,dst.relname,dc.attname,fk.conname,keys.ord
          FROM pg_constraint fk JOIN pg_class src ON src.oid=fk.conrelid
          JOIN pg_namespace ns ON ns.oid=src.relnamespace
          JOIN pg_class dst ON dst.oid=fk.confrelid
          JOIN LATERAL unnest(fk.conkey,fk.confkey) WITH ORDINALITY AS keys(s,d,ord) ON true
          JOIN pg_attribute sc ON sc.attrelid=src.oid AND sc.attnum=keys.s
          JOIN pg_attribute dc ON dc.attrelid=dst.oid AND dc.attnum=keys.d
          WHERE fk.contype='f' AND ns.nspname='public' ORDER BY src.relname,fk.conname,keys.ord"""
    catalog = 'DATABASE()' if dialect=='mysql' else "'public'"
    keys=f"""SELECT k.table_name,k.constraint_name,tc.constraint_type,k.column_name,k.ordinal_position
      FROM information_schema.table_constraints tc JOIN information_schema.key_column_usage k
      ON k.constraint_schema=tc.constraint_schema AND k.table_name=tc.table_name
      AND k.constraint_name=tc.constraint_name WHERE tc.table_schema={catalog}
      AND tc.constraint_type IN ('PRIMARY KEY','UNIQUE')
      ORDER BY k.table_name,k.constraint_name,k.ordinal_position"""
    def read(sql):
        r=native_execute(dialect,target,sql,30,100000)
        if r['status']!='ok':raise RuntimeError('Native schema preflight failed: '+r['status'])
        return r['rows']
    cols={};fks={};constraints={}
    for name,col,kind,pk in read(columns):cols.setdefault(name,[]).append(Column(col,kind,bool(pk)))
    for name,col,dest,key,constraint,position in read(foreign):
        fks.setdefault((name,constraint,dest),[]).append((position,col,key))
    for name,constraint,kind,col,position in read(keys):
        constraints.setdefault((name,constraint,kind),[]).append((position,col))
    if not cols:raise RuntimeError('Empty native schema')
    tables=[]
    for name,values in cols.items():
        primary=();unique=[];grouped=[]
        for (table,constraint,kind),members in constraints.items():
            if table!=name:continue
            ordered=tuple(col for _,col in sorted(members))
            if kind=='PRIMARY KEY':primary=ordered
            else:unique.append(ordered)
        for (table,constraint,target),members in fks.items():
            if table!=name:continue
            members.sort()
            grouped.append((tuple(r[1] for r in members),target,tuple(r[2] for r in members)))
        foreign=tuple((col,target,key) for columns,target,keys in grouped for col,key in zip(columns,keys))
        tables.append(Table(name,tuple(values),foreign,primary,tuple(grouped),tuple(unique)))
    return tuple(tables)
