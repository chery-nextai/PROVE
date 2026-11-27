from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import sqlite3


class SchemaMetadataUnavailable(RuntimeError):
    """Declared metadata cannot be resolved without inventing a key."""


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    primary_key: bool = False


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[Column, ...]
    foreign_keys: tuple[tuple[str, str, str], ...] = ()

    primary_key: tuple[str, ...] = ()
    foreign_key_groups: tuple[tuple[tuple[str, ...], str, tuple[str, ...]], ...] = ()
    unique_keys: tuple[tuple[str, ...], ...] = ()

    def column(self, name):
        return next((c for c in self.columns if c.name.lower() == name.lower()), None)

    def has_column(self, name):
        return self.column(name) is not None


@lru_cache(maxsize=128)
def _tables(path, size, modified_ns):
    # Cache metadata only, never query rows across questions. PRAGMA identifiers
    # originate in sqlite_master and are quoted, not taken from model output.
    with closing(sqlite3.connect(Path(path).as_uri()+'?mode=ro&immutable=1', uri=True)) as con:
        con.text_factory = lambda b: b.decode('utf-8', errors='ignore')
        names = con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        tables = []
        for (name,) in names:
            escaped = name.replace('"', '""')
            info = list(con.execute(f'PRAGMA table_info("{escaped}")'))
            columns = tuple(Column(row[1], (row[2] or 'TEXT').upper(), bool(row[5])) for row in info)
            primary = tuple(row[1] for row in sorted(info, key=lambda r:r[5]) if row[5])
            groups = {}
            for row in con.execute(f'PRAGMA foreign_key_list("{escaped}")'):
                groups.setdefault(row[0], []).append(row)
            grouped = []
            for rows in groups.values():
                rows.sort(key=lambda r:r[1])
                target = rows[0][2]
                target_info = list(con.execute('PRAGMA table_info("'+target.replace('"','""')+'")'))
                target_pk = [r[1] for r in sorted(target_info,key=lambda r:r[5]) if r[5]]
                if any(r[4] is None for r in rows) and (
                        len(target_pk) != len(rows) or
                        any(r[1] >= len(target_pk) for r in rows if r[4] is None)):
                    raise SchemaMetadataUnavailable('Implicit foreign key has no matching declared parent primary key')
                keys = tuple(r[4] if r[4] is not None else target_pk[r[1]] for r in rows)
                grouped.append((tuple(r[3] for r in rows), target, keys))
            foreign = tuple((col,target,key) for cols,target,keys in grouped for col,key in zip(cols,keys))
            unique = []
            for index in con.execute(f'PRAGMA index_list("{escaped}")'):
                # Partial/expression indexes are not unconditional column keys.
                if not index[2] or index[3]=='pk' or index[4]:continue
                members = list(con.execute('PRAGMA index_info("'+index[1].replace('"','""')+'")'))
                if members and all(r[2] is not None for r in members):
                    unique.append(tuple(r[2] for r in members))
            tables.append(Table(name, columns, foreign, primary, tuple(grouped), tuple(unique)))
        return tuple(tables)


class Schema:
    def __init__(self, db, db_id):
        self.db = db
        self.db_id = db_id
        self.dialect = db.dialect
        if self.dialect != 'sqlite':
            self.tables = db.schema_metadata()
            self.sqlite_path = None
            return
        self.sqlite_path = str(db.path.resolve())
        stat = db.path.stat()
        self.tables = _tables(self.sqlite_path, stat.st_size, stat.st_mtime_ns)

    def identifier(self, name):
        # Preserve historical SQLite probe text; native identifiers must be quoted.
        if self.dialect=='sqlite':return name
        mark='`' if self.dialect=='mysql' else '"'
        return mark+name.replace(mark,mark*2)+mark

    def facts(self):
        facts = []
        for table in self.tables:
            for column in table.columns:
                facts.append(f'column:{table.name}.{column.name} {column.type}')
            primary = table.primary_key or tuple(c.name for c in table.columns if c.primary_key)
            if len(primary)==1:facts.append(f'pk:{table.name}.{primary[0]}')
            elif primary:facts.append(f'pk:{table.name}({",".join(primary)})')
            groups = table.foreign_key_groups or tuple(((col,), target, (key,)) for col,target,key in table.foreign_keys)
            for cols,target,keys in groups:
                if len(cols)==1:facts.append(f'fk:{table.name}.{cols[0]}={target}.{keys[0]}')
                else:facts.append(f'fk:{table.name}({",".join(cols)})->{target}({",".join(keys)})')
            facts += [f'unique:{table.name}({",".join(cols)})' for cols in table.unique_keys]
        return facts

    def has_fact(self, reference):
        facts = self.facts()
        ids = {f'column:{table.name}.{column.name}' for table in self.tables for column in table.columns}
        return reference in facts or reference in ids

    def describe(self):
        return '\n'.join(self.facts()) + '\nComposite keys apply jointly, not to each member. UNIQUE may allow NULLs. Only declared keys are listed; missing FK is not proof of no relationship.'

    def table(self, name):
        return next((t for t in self.tables if t.name.lower() == name.lower()), None)

    def column_schema(self, table, column):
        found = self.table(table)
        return found.column(column) if found else None

    def execute_sql(self, sql, timeout_ms=5000):
        result = self.db.execute(sql)
        return result['status'] == 'ok', result.get('rows', []), result.get('error', result['status'] if result['status'] != 'ok' else None)

    def execute_verify_sql(self, sql, limit_rows=5, timeout_ms=5000):
        from prove.database import auto_limit
        limited = auto_limit(sql, limit_rows, self.dialect)
        if limited != sql and self.db.has_result(sql):
            ok, rows, error = self.execute_sql(sql, timeout_ms)
            return ok, rows[:limit_rows], error
        return self.execute_sql(limited, timeout_ms)
