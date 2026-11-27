"""Streaming native data identity. Boundary checks detect drift, not concurrent writers.

Use isolated instances with no external writes. A read-only session alone cannot
provide that guarantee; pre/post equality is additional verification, not a lock.
"""
import hashlib
import json
from prove.native_execute import connect
from sqlglot import exp
from prove.runtime.storage import native_value


def quote(identifier, dialect):
    """Quote catalog-provided names with the selected engine's identifier rules."""
    return exp.to_identifier(identifier, quoted=True).sql(
        dialect='postgres' if dialect == 'postgresql' else dialect)


def row_fingerprint(rows):
    count=total=0
    for row in rows:
        # Preserve types, NULLs, duplicate counts; independent of scan order.
        values=[(type(v).__name__,v) for v in row]
        encoded=json.dumps(values,default=native_value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
        total=(total+int.from_bytes(hashlib.sha256(encoded).digest(),'big')) % (1<<256)
        count+=1
    return dict(rows=count,multiset_sha256_sum=f'{total:064x}')


def database_snapshot(dialect,target,tables):
    conn=connect(dialect,target,timeout=300)
    try:
        cursor=conn.cursor()
        if dialect=='mysql':
            cursor.execute('SET SESSION MAX_EXECUTION_TIME = 300000')
            cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            cursor.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY')
            cursor.execute('SELECT @@session.time_zone,@@session.sql_mode,@@session.collation_connection,@@session.transaction_isolation,CURRENT_USER()')
        else:
            cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            cursor.execute("SET LOCAL statement_timeout = '300s'")
            cursor.execute("SELECT current_setting('TimeZone'),current_setting('DateStyle'),current_setting('search_path'),current_setting('default_transaction_isolation'),current_user")
        session=list(cursor.fetchone());cursor.close()
        content={}
        for table in tables:
            if dialect=='mysql':
                import pymysql
                cursor=conn.cursor(pymysql.cursors.SSCursor)
            else:cursor=conn.cursor(name='prove_snapshot')
            columns=','.join(quote(c.name,dialect) for c in table.columns)
            cursor.execute('SELECT '+columns+' FROM '+quote(table.name,dialect))
            def rows():
                while True:
                    batch=cursor.fetchmany(1000)
                    if not batch:break
                    yield from batch
            content[table.name]=row_fingerprint(rows())
            cursor.close()
        return dict(session=session,tables=content)
    except Exception as exc:
        raise RuntimeError('Native snapshot failed: '+type(exc).__name__) from None
    finally:
        try:conn.rollback()
        finally:conn.close()
