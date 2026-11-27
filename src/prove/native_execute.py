from pathlib import Path
from sqlglot import exp
from urllib.parse import urlsplit, unquote
import math
import sqlglot
import sqlite3
import time


DIALECTS={'sqlite':'sqlite','mysql':'mysql','postgresql':'postgres'}


FORBIDDEN_FUNCTIONS={'load_extension','readfile','writefile','pg_read_file','pg_read_binary_file',
                     'pg_ls_dir','pg_stat_file','dblink','dblink_exec','pg_sleep','sleep','benchmark',
                     'set_config','pg_terminate_backend','pg_cancel_backend','nextval','setval',
                     'lo_import','lo_export','load_file','get_lock','release_lock'}


def read_query(sql, dialect):
    try:
        statements=sqlglot.parse(sql,read=DIALECTS[dialect])
    except sqlglot.errors.SqlglotError as exc:
        raise ValueError('Invalid query') from exc
    if len(statements)!=1 or not isinstance(statements[0],exp.Query):
        raise ValueError('Expected one read-only SELECT query')
    ast=statements[0]
    if ast.find(exp.Into) or ast.find(exp.Lock) or any(isinstance(n,(exp.Insert,exp.Delete,exp.Update,exp.Create,exp.Drop,exp.Command)) for n in ast.walk()):
        raise ValueError('Query cannot write, lock or contain commands')
    for f in ast.find_all(exp.Func):
        name=f.name.lower() if isinstance(f,exp.Anonymous) else f.sql_name().lower()
        if name in FORBIDDEN_FUNCTIONS or name.startswith(('pg_advisory_','pg_logical_')):
            raise ValueError('Side-effect/file functions are not allowed')
    return ast


def connect(dialect, target, timeout=30):
    """Target is a private DSN; never include it or driver tracebacks in reports."""
    if dialect=='mysql':
        import pymysql
        p=urlsplit(target)
        if p.scheme!='mysql' or p.query or p.fragment or not p.hostname or not p.username or not p.path.strip('/'):
            raise ValueError('Expected mysql://user:password@host:port/database without query')
        return pymysql.connect(host=p.hostname,port=p.port or 3306,user=unquote(p.username),
            password=unquote(p.password or ''),database=unquote(p.path.lstrip('/')),
            connect_timeout=5,read_timeout=math.ceil(timeout)+5,write_timeout=10,charset='utf8mb4',autocommit=False)
    import psycopg
    p=urlsplit(target)
    if p.scheme not in {'postgres','postgresql'} or p.query or p.fragment:
        raise ValueError('Expected postgresql://user:password@host:port/database without query')
    return psycopg.connect(target,connect_timeout=5)


def error_text(exc):
    # Connection exceptions can echo credentials/DSNs. Query errors usually
    # contain only SQL details; scrub DSN-like strings defensively regardless.
    import re
    message=str(exc)
    message=re.sub(r'(?i)(?:mysql|postgres(?:ql)?)://\S+','[connection redacted]',message)
    message=re.sub(r"(?i)(password|passwd)\s*[=:]\s*\S+",r'\1=[redacted]',message)
    return message[:1200]


def execute(dialect, target, sql, timeout=30, max_rows=100000):
    if not math.isfinite(timeout) or timeout<=0 or max_rows<1:
        raise ValueError('Positive timeout and max_rows required')
    started=time.monotonic()
    try:
        read_query(sql,dialect)
    except ValueError as exc:
        return dict(status='rejected',error=str(exc),seconds=time.monotonic()-started)
    conn=None
    try:
        if dialect=='sqlite':
            file=Path(target)
            if not file.is_file():return dict(status='infrastructure_error',error='SQLite database missing')
            conn=sqlite3.connect(file.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
            conn.execute('PRAGMA query_only=ON')
            conn.set_progress_handler(lambda:time.monotonic()-started>timeout,1000)
            allowed={sqlite3.SQLITE_SELECT,sqlite3.SQLITE_READ,sqlite3.SQLITE_FUNCTION,sqlite3.SQLITE_RECURSIVE}
            conn.set_authorizer(lambda action,*args:sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY)
            cursor=conn.execute(sql)
        else:
            try:conn=connect(dialect,target,timeout)
            except Exception as exc:
                return dict(status='infrastructure_error',error='Target connection unavailable: '+type(exc).__name__)
            cursor=conn.cursor()
            if dialect=='mysql':
                cursor.execute('SET SESSION MAX_EXECUTION_TIME = %s',(max(1,int(timeout*1000)),))
                cursor.execute('START TRANSACTION READ ONLY')
                cursor.close()
                import pymysql
                cursor=conn.cursor(pymysql.cursors.SSCursor)
            else:
                cursor.execute('SET TRANSACTION READ ONLY')
                cursor.execute("SELECT set_config('statement_timeout', %s, true)",(str(max(1,int(timeout*1000))),))
                cursor.close()
                cursor=conn.cursor(name='prove_readonly')
            cursor.execute(sql)
        rows=cursor.fetchmany(max_rows+1)
        if len(rows)>max_rows:
            return dict(status='row_limit',row_limit=max_rows,seconds=time.monotonic()-started)
        return dict(status='ok',rows=list(rows),columns=[c[0] for c in cursor.description],
                    row_count=len(rows),seconds=time.monotonic()-started)
    except Exception as exc:
        state=getattr(exc,'sqlstate',None)
        vendor=exc.args[0] if exc.args else None
        timed=state=='57014' or vendor in {3024,1317} or (dialect=='sqlite' and time.monotonic()-started>=timeout)
        return dict(status='timeout' if timed else 'error',error=error_text(exc),seconds=time.monotonic()-started)
    finally:
        if conn is not None:
            if dialect!='mysql':
                try:conn.rollback()
                except Exception:pass
            conn.close()
