"""Bounded read-only Maple support with separate setup accounting.

Rules and data representations derive from the upstream artifact through a
reviewed local port. Setup sampling is cached as immutable facts; task probes
always bind the current question's Database. See README and provenance.json.
"""
import re
import sqlite3
import threading
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import sqlglot
import sqlglot.expressions
import sqlglot.optimizer.scope
from sqlglot.optimizer.qualify import qualify

from prove.schema import Column, Table

# ---------------------------------------------------------------- dialect ---
from sqlglot.dialects.sqlite import SQLite

SQLite_Dialects = SQLite()
SQLite_Dialects.IDENTIFIER_START = '`'
SQLite_Dialects.IDENTIFIER_END = '`'


class FunctionTimedOut(Exception):
    """Local stand-in for func_timeout.FunctionTimedOut (upstream sets execution_result='timeout')."""


class DispatchError(Exception):
    pass


class NoForeignKeyError(Exception):
    pass


class NoAliasError(Exception):
    pass


class NoSuchTableError(Exception):
    pass


class NoSuchColumnError(Exception):
    pass


# ------------------------------------------------------------ value kinds ---
from functools import lru_cache


@lru_cache(maxsize=1)
def _load_classifier():
    """Load the official NER pipeline lazily; never download or silently fall back."""
    try:
        import spacy
        classifier = spacy.load("en_core_web_sm")
        if "ner" not in classifier.pipe_names:
            raise ValueError("en_core_web_sm has no NER pipeline")
        labels = set(classifier.get_pipe("ner").labels)
        if not {"DATE", "TIME", "CARDINAL"}.issubset(labels):
            raise ValueError("en_core_web_sm is missing DATE/TIME/CARDINAL labels")
        return classifier
    except Exception as exc:
        raise SetupUnavailable(
            "Maple requires official spaCy en_core_web_sm NER (DATE/TIME/CARDINAL); "
            "install requirements-retrieval.txt in an isolated supported environment. "
            "No regex fallback is permitted. " + str(exc)
        ) from exc


def check_nlp_resources():
    """Preflight hook: raise SetupUnavailable when the official classifier is absent."""
    classifier = _load_classifier()
    from importlib.metadata import version, PackageNotFoundError
    try:
        spacy_version = version("spacy")
    except PackageNotFoundError:
        spacy_version = "test-injected"
    return {"classifier": "spacy", "spacy_version": spacy_version,
            "model": "en_core_web_sm", "model_version": classifier.meta.get("version"),
            "labels": ["DATE", "TIME", "CARDINAL"], "fallback": False}


def _has_entity(text, label):
    # This is the upstream utils/nlp.py decision: any entity of the requested label.
    return any(entity.label_ == label for entity in _load_classifier()(text).ents)


def is_date(date_str) -> bool:
    return _has_entity(date_str, "DATE")


def is_time(time_str) -> bool:
    return _has_entity(time_str, "TIME")


def is_number(number_str) -> bool:
    return _has_entity(number_str, "CARDINAL")


# NOTE: The ORDER Matters (upstream config.py).
ISO_DATE_FORMATS = [
    (r'(\d{4})-(\d{2})-(\d{2})\s(\d{2}):(\d{2}):(\d{2}).(\d{3})', '%Y-%m-%d %H:%M:%S.%f'),
    (r'(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2}).(\d{3})', '%Y-%m-%dT%H:%M:%S.%f'),
    (r'(\d{4})-(\d{2})-(\d{2})\s(\d{2}):(\d{2}):(\d{2})', '%Y-%m-%d %H:%M:%S'),
    (r'(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})', '%Y-%m-%dT%H:%M:%S'),
    (r'(\d{4})-(\d{2})-(\d{2})\s(\d{2}):(\d{2})', '%Y-%m-%d %H:%M'),
    (r'(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})', '%Y-%m-%dT%H:%M'),
    (r'(\d{4})-(\d{2})-(\d{2})', '%Y-%m-%d'),
]

USER_DEFINED_DATE_FORMATS = [
    (r'(\d{4})(\d{2})(\d{2})\s(\d{2})(\d{2})(\d{2})', '%Y%m%d %H%M%S'),
    (r'(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})', '%Y-%m-%dT%H:%M'),
    (r'(\d{2})-(\d{2})-(\d{4})\s(\d{2}):(\d{2})', '%d-%m-%Y %H:%M'),
    (r'(\d{2})-(\d{2})-(\d{2})', '%y-%m-%d'),
    (r'(\d{2})/(\d{2})/(\d{4})', '%m/%d/%Y'),
    (r'(\d{4})/(\d{2})/(\d{2})', '%Y/%m/%d'),
    (r'(\d{2})-(\d{2})', '%m-%d'),
]

DATE_FORMATS = ISO_DATE_FORMATS + USER_DEFINED_DATE_FORMATS

TIME_FORMATS = [
    (r'(\d{2}):(\d{2}):(\d{2}).(\d{3})', '%H:%M:%S.%f'),
    (r'(\d{2}):(\d{2}):(\d{2})', '%H:%M:%S'),
    (r'(\d{2}):(\d{2})', '%H:%M'),
    (r'(\d{1}):(\d{2}).(\d{3})', '%M:%S.%f'),
    (r'(\d{1}):(\d{2})', '%M:%S'),
]


# -------------------------------------------------------------------- DSU ---
class TableColumnPair:
    def __init__(self, table: str, column: str):
        self.table = table
        self.column = column

    def __eq__(self, other):
        return self.table == other.table and self.column == other.column

    def __lt__(self, other):
        return (self.table, self.column) < (other.table, other.column)

    def __hash__(self):
        return hash((self.table, self.column))

    def __repr__(self):
        return f"{self.table}.{self.column}"

    def __str__(self):
        return f"{self.table}.{self.column}"


class DSU:
    def __init__(self, elements: list):
        assert len(elements) == len(set(elements)), "Elements should be unique."
        self.parent = {x: x for x in elements}
        self.size = {x: 1 for x in elements}

    def find(self, x):
        if x == self.parent[x]:
            return x
        self.parent[x] = self.find(self.parent[x])
        return self.parent[x]

    def union(self, x, y):
        px, py = self.find(x), self.find(y)
        if px != py:
            self.parent[px] = py
            self.size[py] += self.size[px]

    def get_size(self, x) -> int:
        return self.size[self.find(x)]

    def same(self, x, y) -> bool:
        return self.find(x) == self.find(y)


def minDistance(word1: str, word2: str) -> int:
    n1, n2 = len(word1), len(word2)
    dp = [[0] * (n2 + 1) for _ in range(n1 + 1)]
    for j in range(1, n2 + 1):
        dp[0][j] = dp[0][j - 1] + 1
    for i in range(1, n1 + 1):
        dp[i][0] = dp[i - 1][0] + 1
    for i in range(1, n1 + 1):
        for j in range(1, n2 + 1):
            if word1[i - 1] == word2[j - 1]:
                dp[i][j] = dp[i - 1][j - 1]
            else:
                dp[i][j] = min(dp[i][j - 1], dp[i - 1][j], dp[i - 1][j - 1]) + 1
    return dp[-1][-1]


# ------------------------------------------------------- sidecar probes ---
from contextlib import contextmanager
import time

class SetupUnavailable(RuntimeError):
    pass

@contextmanager
def setup_connection(db):
    started = time.monotonic()
    from contextlib import closing
    with closing(sqlite3.connect(db.path.resolve().as_uri()+'?mode=ro&immutable=1', uri=True)) as connection:
        connection.text_factory = lambda b:b.decode('utf-8', errors='ignore')
        connection.execute('PRAGMA query_only=ON')
        class Setup:
            def execute(self, sql):
                db.maple_setup_calls = getattr(db, 'maple_setup_calls', 0)+1
                query_started = time.monotonic()
                connection.set_progress_handler(lambda:time.monotonic()-query_started>=getattr(db,'maple_setup_timeout',30),1000)
                try:
                    cursor=connection.execute(sql)
                    limit=getattr(db,'maple_setup_row_limit',100000)
                    values=cursor.fetchmany(limit+1)
                except sqlite3.Error as exc:
                    if not hasattr(db,'maple_setup_log'):db.maple_setup_log=[]
                    db.maple_setup_log.append(dict(sql=sql,status='failed',error_type=type(exc).__name__,seconds=time.monotonic()-query_started))
                    raise SetupUnavailable('Maple setup query failed; incomplete schema mining is not allowed') from exc
                if len(values)>limit:
                    raise SetupUnavailable('Maple setup row limit exceeded; cannot silently truncate distinct values')
                if not hasattr(db,'maple_setup_log'):db.maple_setup_log=[]
                db.maple_setup_log.append(dict(sql=sql,row_count=len(values),seconds=time.monotonic()-query_started,status='ok'))
                class Rows:
                    def fetchall(self):return values
                    def fetchone(self):return values[0] if values else None
                return Rows()
        try:yield Setup()
        finally:db.maple_setup_seconds = getattr(db,'maple_setup_seconds',0)+time.monotonic()-started

def setup_schema(db):
    """Read declared columns/keys through two separately metered setup queries."""
    with setup_connection(db) as con:
        columns = con.execute("SELECT m.name,p.name,p.type,p.pk FROM sqlite_master AS m JOIN pragma_table_info(m.name) AS p ON 1 WHERE m.type='table' AND m.name NOT LIKE 'sqlite_%' ORDER BY m.name,p.cid").fetchall()
        foreign = con.execute("SELECT m.name,f.id,f.seq,f.[table],f.[from],f.[to] FROM sqlite_master AS m JOIN pragma_foreign_key_list(m.name) AS f ON 1 WHERE m.type='table' AND m.name NOT LIKE 'sqlite_%' ORDER BY m.name,f.id,f.seq").fetchall()
    names=list(dict.fromkeys(row[0] for row in columns))
    pks={name:tuple(row[1] for row in sorted((r for r in columns if r[0]==name and r[3]),key=lambda r:r[3])) for name in names}
    tables=[]
    for name in names:
        edges=[]
        for _,ident,seq,target,source,key in [r for r in foreign if r[0]==name]:
            if key is None:
                primary=next((v for k,v in pks.items() if k.lower()==target.lower()),())
                if seq>=len(primary):raise RuntimeError('Implicit foreign key has no declared parent key')
                key=primary[seq]
            edges.append((source,target,key))
        tables.append(Table(name,tuple(Column(row[1],row[2] or 'TEXT',bool(row[3])) for row in columns if row[0]==name),tuple(edges),pks[name]))
    class Metadata:
        def __init__(self):self.tables=tuple(tables)
        def facts(self):
            result=[]
            for table in self.tables:
                result.extend(f'column:{table.name}.{c.name} {c.type}' for c in table.columns)
                result.extend(f'pk:{table.name}.{c}' for c in table.primary_key)
                result.extend(f'fk:{table.name}.{c}={target}.{key}' for c,target,key in table.foreign_keys)
            return result
    return Metadata()


_ORDERABLE_TEMPLATE = "SELECT DISTINCT `{column}` FROM `{table}` WHERE `{column}` IS NOT NULL ORDER BY `{column}` DESC;"


def _is_orderable_sidecar(con, table: str, column: str) -> bool:
    """Upstream order_check._is_orderable against the sidecar connection."""
    def contain_number(string) -> bool:
        return bool(re.search(r'\d', string))

    try:
        rows = con.execute(_ORDERABLE_TEMPLATE.format(column=column, table=table)).fetchall()
    except sqlite3.Error:
        return False
    if not rows or rows[0][0] is None:
        return False
    if not contain_number(str(rows[0][0])):
        # whether order by alphabet?
        return False
    format_string = re.sub(r'\d', 'x', str(rows[0][0]))
    pattern = '^' + re.sub(r'x', r'\\d', format_string) + '$'
    for row in reversed(rows):
        if not re.match(pattern, str(row[0])):
            return False
    return True


# --------------------------------------------------------------- MapleDB ---
class MapleDB:
    """Upstream ``Database`` rebuilt on comparison harness schema facts + wrapper execution."""

    def __init__(self, db_id: str, db):
        self.db_id = db_id
        self._db = db
        self.db_path = db.path

        schema_api = setup_schema(db)
        self._tables_api = schema_api
        self.schema: Dict[str, Dict[str, dict]] = {}
        self.pkfk = {'pk_dict': {}, 'fk_dict': {}}
        for table in schema_api.tables:
            columns = {}
            pks = []
            for column in table.columns:
                columns[column.name] = {'type': (column.type or 'TEXT').split('(')[0].upper(),
                                        'description': column.name}
                if column.primary_key:
                    pks.append(column.name)
            self.schema[table.name] = columns
            self.pkfk['pk_dict'][table.name] = pks

        # Upstream reads pk/fk straight from sqlite PRAGMAs (utils/pkfk.py) and
        # resolves ``REFERENCES t`` edges that omit the parent column from the
        # parent's primary keys (single PK: use it; multi PK: match by source
        # column name). Reproduce that here; an edge that cannot be resolved
        # would trip upstream's ``assert fk[3] and fk[2] and to_col`` and is
        # dropped defensively instead.
        for table in schema_api.tables:
            fk_items = []
            for col, target, key in table.foreign_keys:
                if key is None and col is not None and target is not None:
                    target_pks = self.pkfk['pk_dict'].get(target, [])
                    if len(target_pks) == 1:
                        key = target_pks[0]
                    elif len(target_pks) > 1:
                        for pk_col in target_pks:
                            if pk_col.lower() == col.lower():
                                key = pk_col
                                break
                if col is None or target is None or not key:
                    continue
                fk_items.append({'from_col': col, 'to_table': target, 'to_col': key})
            self.pkfk['fk_dict'][table.name] = fk_items

        self._schema4sqlglot = {table: {col: info['type'] for col, info in cols.items()}
                                for table, cols in self.schema.items()}

        # Frozen-facts rendering of [Database info]/[Foreign keys] (same mapping as
        # the suspicion-triggered adapter already in the registry).
        facts = schema_api.facts()
        self.schema_prompt = '\n'.join(f for f in facts if not f.startswith('fk:'))
        self.fk_prompt = '\n'.join(f for f in facts if f.startswith('fk:')) or '(none)'

        self._mine_schema()

        self.init_disjoint_set()
        self.init_fk_relationship()

    # -- one-time schema mining (upstream init_orderable/add_date_time_format/
    #    add_distinct_value), on the sidecar connection -----------------------
    def _mine_schema(self) -> None:
        for table in self.schema:
            for col in self.schema[table]:
                self.schema[table][col]['date_format'] = None
                self.schema[table][col]['time_format'] = None
                self.schema[table][col]['distinct_val'] = None
                self.schema[table][col]['orderable'] = True
        with setup_connection(self._db) as con:
            for table in self.schema.keys():
                for col, info in self.schema[table].items():
                    if info['type'] == 'TEXT':
                        # Upstream init_orderable guards _is_orderable with a
                        # broad except -> False: the dynamically built regex
                        # crashes on values containing metacharacters.
                        try:
                            info['orderable'] = _is_orderable_sidecar(con, table, col)
                        except SetupUnavailable:
                            raise
                        except Exception:
                            info['orderable'] = False
                    self._add_date_time_format(con, table, col, info)
                    if info['type'] == 'TEXT':
                        info['distinct_val'] = self._get_distinct_value_chess(con, table, col)

    def _sample_value(self, con, table: str, col: str):
        try:
            row = con.execute(f"SELECT `{col}` FROM `{table}` "
                              f"WHERE `{col}` IS NOT NULL AND `{col}` != '' LIMIT 1").fetchone()
        except sqlite3.Error:
            return None
        return row[0] if row else None

    def _add_date_time_format(self, con, table: str, col: str, info: dict) -> None:
        if info['type'] not in ('TEXT', 'DATE'):
            return
        sample = self._sample_value(con, table, col)
        if sample is None:
            return
        if not isinstance(sample, str):
            sample = str(sample)
        if is_date(sample) or info['type'] == 'DATE':
            for date_pattern, strftime_pattern in DATE_FORMATS:
                if re.match(date_pattern, sample):
                    info['date_format'] = (date_pattern, strftime_pattern)
                    break
        if is_time(sample) or info['type'] == 'TEXT':
            for time_pattern, strftime_pattern in TIME_FORMATS:
                if re.match(time_pattern, sample):
                    info['time_format'] = (time_pattern, strftime_pattern)
                    break

    def _get_distinct_value_chess(self, con, table: str, column: str) -> Optional[set]:
        if any(keyword in column.lower() for keyword in
               ["_id", " id", "url", "email", "web", "time", "phone", "date", "address"]) \
                or column.endswith("Id"):
            return None
        try:
            result = con.execute(f"""
                SELECT SUM(LENGTH(unique_values)), COUNT(unique_values)
                FROM (
                    SELECT DISTINCT `{column}` AS unique_values
                    FROM `{table}`
                    WHERE `{column}` IS NOT NULL
                ) AS subquery
            """).fetchone()
        except sqlite3.Error:
            return None
        sum_of_lengths, count_distinct = result
        if sum_of_lengths is None or count_distinct == 0:
            return None
        average_length = sum_of_lengths / count_distinct
        if ("name" in column.lower() and sum_of_lengths < 5000000) \
                or (sum_of_lengths < 2000000 and average_length < 25):
            try:
                rows = con.execute(f"SELECT DISTINCT `{column}` FROM `{table}` "
                                   f"WHERE `{column}` IS NOT NULL").fetchall()
            except sqlite3.Error:
                return None
            return {str(value[0]) for value in rows if value[0] is not None}
        return None

    # -- execution -----------------------------------------------------------
    def execute_query(self, query: str, fetch: Optional[Union[str, int]] = "all", idx=None):
        """Repair-time execution through the comparison harness wrapper (counts toward db_calls)."""
        result = self._db.execute(query.rstrip().rstrip(';'))
        status = result['status']
        if status == 'ok':
            rows = result.get('rows', [])
            if fetch == 'all':
                return rows
            if isinstance(fetch, int) and fetch > 0:
                return rows[:fetch]
            return rows
        if status == 'row_limit':
            # Result too large to materialise; a bounded fetch can still be served.
            if fetch is not None and fetch != 'all':
                limit = 1 if fetch == 'one' else fetch
                wrapped = self._db.execute(f"SELECT * FROM ({query.rstrip().rstrip(';')}) LIMIT {int(limit)}")
                if wrapped['status'] == 'ok':
                    return wrapped['rows']
            raise RowLimitExceeded(f"row limit {result.get('row_limit')} exceeded")
        if status == 'timeout':
            raise FunctionTimedOut('timeout')
        # error / rejected / budget_exhausted / infrastructure_error all surface as
        # sqlite-style failures; the message keeps the upstream regex surface.
        raise sqlite3.OperationalError(str(result.get('error', status)))

    def is_executable(self, query: str, idx=None) -> None:
        """Raise when not executable (upstream used EXPLAIN; the wrapper executes)."""
        self.execute_query(query, fetch=None, idx=idx)

    def execution_match(self, sql: str, other_sql: str, force=False) -> tuple:
        """Upstream Database.execution_match with gold comparison disabled.

        ``force=False`` mirrors ``evaluation=False`` upstream: ``(0, '')`` without
        executing anything. ``force=True`` compares two candidate result sets.
        """
        if not force:
            return 0, ''
        try:
            other_result = self.execute_query(other_sql)
        except FunctionTimedOut:
            return 0, 'timeout'
        except BaseException as be:
            return 0, str(be)
        res, result = 0, None
        try:
            pred_result = self.execute_query(sql)
            if set(pred_result) == set(other_result):
                res = 1
        except sqlite3.OperationalError as oe:
            result = str(oe)
        except FunctionTimedOut:
            result = 'timeout'
        except BaseException as be:
            result = str(be)
        return res, result

    # -- schema lookup --------------------------------------------------------
    def get_columns_from_table(self, table_name: str) -> dict:
        for table in self.schema.keys():
            if table.lower() == table_name.lower():
                return self.schema[table]
        raise NoSuchTableError

    def get_column_info(self, table_name: str, column_name: str):
        columns = self.get_columns_from_table(table_name)
        for column in columns.keys():
            if column.lower() == column_name.lower():
                return columns[column]
        raise NoSuchColumnError

    def column_in_table(self, table_name: str, column_name: str) -> bool:
        try:
            self.get_column_info(table_name, column_name)
            return True
        except NoSuchColumnError:
            return False

    def is_column_in_any_table(self, column_name: str) -> bool:
        for table in self.schema.keys():
            for column in self.schema[table].keys():
                if column.lower() == column_name.lower():
                    return True
        return False

    def is_orderable(self, table: str, column: str) -> bool:
        column_info = self.get_column_info(table, column)
        if column_info['type'] != 'TEXT':
            return True
        return column_info['orderable']

    def get_fk_from_table(self, table_name: str) -> list:
        for table in self.pkfk['fk_dict'].keys():
            if table.lower() == table_name.lower():
                return self.pkfk['fk_dict'][table]
        raise NoSuchTableError

    def _resolve_schema_pair(self, table: str, column: str):
        """Map a (table, column) mention onto the exact schema keys, or None.

        SQLite keeps FK references verbatim from the DDL text, so a declared
        ``REFERENCES country`` surfaces as to_table='country' while the schema
        key is 'Country'. Upstream (PRAGMA sources on both sides) hits the same
        mismatch and would KeyError; resolve to the schema key here and drop
        the edge when either end is not in the schema at all.
        """
        for tbl in self.schema:
            if tbl.lower() != (table or '').lower():
                continue
            for col in self.schema[tbl]:
                if col.lower() == (column or '').lower():
                    return TableColumnPair(tbl, col)
            return None
        return None

    def init_disjoint_set(self) -> None:
        tbl_col_list = []
        for tbl_name in self.schema.keys():
            for col_name in self.schema[tbl_name].keys():
                tbl_col_list.append(TableColumnPair(tbl_name, col_name))
        self.disjoint_set = DSU(tbl_col_list)
        for from_tbl in list(self.pkfk['fk_dict'].keys()):
            try:
                fks = self.get_fk_from_table(from_tbl)
            except NoSuchTableError:
                continue
            for fk in fks:
                left = self._resolve_schema_pair(from_tbl, fk['from_col'])
                right = self._resolve_schema_pair(fk['to_table'], fk['to_col'])
                if left is None or right is None:
                    continue
                try:
                    self.disjoint_set.union(left, right)
                except AssertionError:
                    continue

    def column_exist_fk_relationship(self, table1: str, col1: str, table2: str, col2: str) -> bool:
        # Upstream pins sqlglot 25.21.1, whose qualify() preserves identifier
        # case, so DSU keys and AST names always matched exactly. sqlglot 30.x
        # lower-cases unquoted identifiers in qualify(), so resolve both sides
        # case-insensitively to keep the same FK-relation semantics.
        def resolve(pair):
            for key in self.disjoint_set.parent:
                if key.table.lower() == pair.table.lower() and key.column.lower() == pair.column.lower():
                    return key
            return pair
        return self.disjoint_set.same(resolve(TableColumnPair(table1, col1)),
                                      resolve(TableColumnPair(table2, col2)))

    def _get_fk_relationship(self, current_tbl, target_tbl, current_path, fk_paths, visited):
        visited.append(current_tbl)
        if current_tbl.lower() == target_tbl.lower():
            fk_paths.append(deepcopy(current_path))
            visited.pop()
            return

        try:
            outgoing = self.get_fk_from_table(current_tbl)
        except NoSuchTableError:
            outgoing = []
        for fk in outgoing:
            to_tbl = fk['to_table']
            if any(t.lower() == to_tbl.lower() for t in visited):
                continue
            current_path.append({"T1": current_tbl, "C1": fk['from_col'],
                                 "T2": to_tbl, "C2": fk['to_col']})
            self._get_fk_relationship(to_tbl, target_tbl, current_path, fk_paths, visited)
            current_path.pop()

        for tbl in self.schema.keys():
            if tbl.lower() == current_tbl.lower() or any(t.lower() == tbl.lower() for t in visited):
                continue
            for fk in self.pkfk['fk_dict'].get(tbl, []):
                if fk['to_table'].lower() == current_tbl.lower():
                    current_path.append({
                        "T1": current_tbl, "C1": fk['to_col'],
                        "T2": tbl, "C2": fk['from_col']
                    })
                    self._get_fk_relationship(tbl, target_tbl, current_path, fk_paths, visited)
                    current_path.pop()
        visited.pop()

    def get_fk_relationship(self, table1: str, table2: str) -> List[List[Dict[str, str]]]:
        fk_paths, current_path, visited = [], [], [table1]
        self._get_fk_relationship(table1, table2, current_path, fk_paths, visited)
        return deepcopy(fk_paths)

    def init_fk_relationship(self) -> None:
        self.fk_relationship: Dict[str, Dict[str, List]] = {}
        for table1 in self.schema.keys():
            for table2 in self.schema.keys():
                if table1 == table2:
                    continue
                fk_paths = self.get_fk_relationship(table1, table2)
                if len(fk_paths) > 0:
                    self.fk_relationship.setdefault(table1, {})[table2] = fk_paths

    def val_vec_query(self, table: str, column: str, text, top_k: int = 3):
        return self.retrieval.query(self.db_id, table, column, text, top_k)



class RowLimitExceeded(Exception):
    pass


# -------------------------------------------------------- db registry ---
from contextvars import ContextVar

_registry = ContextVar('maple_database_registry', default=None)

class CaseRegistry:
    def __getitem__(self, key):
        return _registry.get()[key]

DBs = CaseRegistry()

_setup_cache = {}
_setup_lock = threading.Lock()

def clear_setup_cache():
    """Tests/explicit new experiment may discard reusable immutable setup facts."""
    with _setup_lock:_setup_cache.clear()

def get_or_create_db(db_id, db, retrieval=None):
    check_nlp_resources()  # setup cache must not bypass required classifier preflight
    # Cache only deep-copied setup facts. Never cache a live query budget/client.
    stat=db.path.stat()
    key=(str(db.path.resolve()),stat.st_size,stat.st_mtime_ns,getattr(db,'maple_setup_row_limit',100000),getattr(db,'maple_setup_timeout',30))
    with _setup_lock:
        snapshot=_setup_cache.get(key)
        if snapshot is None:
            mapledb=MapleDB(db_id,db)
            snapshot=deepcopy({k:v for k,v in vars(mapledb).items() if k not in {'_db','_tables_api','retrieval','db_id','db_path'}})
            if len(_setup_cache)>=32:_setup_cache.clear()
            _setup_cache[key]=snapshot
        else:
            mapledb=MapleDB.__new__(MapleDB)
            vars(mapledb).update(deepcopy(snapshot))
            mapledb._db=db
            mapledb.db_path=db.path
            mapledb.db_id=db_id
        mapledb.retrieval=retrieval
    _registry.set({db_id:mapledb})
    return mapledb

# Upstream config.py keeps ``debugging = False`` (and ``evaluation = False``);
# only the debug flag is still referenced (SQL._unalias_check).
debugging = False


# ---------------------------------------------------------------- SQL ---
class SQL:
    def __init__(self, sql: str, question_id=None, db_id: str = None, gold_sql: str = None,
                 question=None, evidence=None):
        self.statement = sql
        self.repairer_log = []
        self.parsed = None
        self.scope_root = None

        self.question_id = question_id
        self.gold_sql = gold_sql          # never executed: gold accounting is disabled upstream
        self.db_id = db_id
        self.question = question
        self.evidence = evidence

        self.execution_result = None
        self.partial_result = None

        self.qualified: bool = False
        self.unaliased: bool = False
        self.executable: bool = False
        self._update_parse()

        self.debug: bool = False
        self.repair_prompt: set = set()
        self.fake_mapping: list = []

    def update(self, statement: str, repairer: str, errmsg, e: Exception = None):
        self.repairer_log.append({"before": self.statement, "after": statement,
                                  "repairer": repairer, "errmsg": errmsg, "exception": e})
        self.statement = statement
        self._update_parse()

    def partial_update(self):
        self.statement = self.parsed.sql(dialect=SQLite_Dialects)
        self.executable = False
        self.execution_result = None
        self.scope_root = self._build_scope_root()
        try:
            self.is_executable()
            self.executable = True
        except FunctionTimedOut:
            self.execution_result = 'timeout'
            self.executable = False
        except Exception as e:
            self.execution_result = str(e)
            self.executable = False
        if self.executable:
            self._qualify()
            self._identifier_unalias()

    def execute(self, fetch: Union[str, int] = "all") -> List:
        if self.execution_result:
            if self.executable:
                if fetch == "all":
                    return self.execution_result
                elif fetch == "one":
                    return [self.execution_result[:1]]
                elif isinstance(fetch, int):
                    assert fetch > 0
                    if len(self.execution_result) > fetch:
                        return self.execution_result[:fetch]
                    return self.execution_result
                else:
                    assert False, "Invalid value of 'fetch'"
            else:
                raise sqlite3.OperationalError(self.execution_result)
        db: MapleDB = DBs[self.db_id]
        if fetch == "all":
            self.execution_result = db.execute_query(query=self.statement, fetch=fetch, idx=self.question_id)
            self.partial_result = self.execution_result
            return self.execution_result
        elif fetch == "one":
            fetch = 1
        if fetch < 5:
            self.partial_result = db.execute_query(query=self.statement, fetch=5, idx=self.question_id)
        else:
            self.partial_result = db.execute_query(query=self.statement, fetch=fetch, idx=self.question_id)
        if isinstance(fetch, int):
            return self.partial_result[:fetch]
        raise Exception

    def _update_parse(self):
        self.executable = False
        self.execution_result = None
        self.partial_result = None

        try:
            self.parsed = sqlglot.parse_one(self.statement, read='sqlite')

            # some literal will be accidentally parsed to column, we make fix here.
            for col_exp in self.parsed.find_all(sqlglot.expressions.Column):
                if not col_exp.table and not DBs[self.db_id].is_column_in_any_table(col_exp.name) \
                        and col_exp.args['this'].quoted:
                    col_exp.replace(sqlglot.expressions.Literal.string(col_exp.name))

            self.statement = self.parsed.sql(dialect=SQLite_Dialects)
        except Exception:
            self.parsed = None

        self.scope_root = self._build_scope_root()

        try:
            self.is_executable()
            self.executable = True
        except FunctionTimedOut:
            self.execution_result = 'timeout'
            self.executable = False
        except Exception as e:
            self.execution_result = str(e)
            self.executable = False

        if self.executable:
            self._qualify()
            self._identifier_unalias()

    def _build_scope_root(self):
        if self.parsed is None:
            return None
        try:
            return sqlglot.optimizer.scope.build_scope(self.parsed)
        except Exception:
            return None

    def is_executable(self):
        db: MapleDB = DBs[self.db_id]
        db.is_executable(query=self.statement, idx=self.question_id)

    def _qualify(self) -> None:
        try:
            qualified_ast = qualify(
                expression=self.parsed,
                schema=DBs[self.db_id]._schema4sqlglot,
                infer_schema=False,
                dialect=SQLite_Dialects
            )
            self.parsed = qualified_ast
            self.qualified = True
        except Exception:
            self.qualified = False

    def _identifier_unalias(self) -> None:
        self.unaliased = False
        if not self.parsed:
            return
        if not self.qualified:
            return

        db: MapleDB = DBs[self.db_id]
        root = self.scope_root

        for scope in root.traverse():
            for identifier in scope.find_all(sqlglot.expressions.Identifier):
                if identifier.arg_key != 'table':
                    continue
                if 'table_name' in identifier.args:
                    continue

                identifier_unaliased = False

                try:
                    db.get_columns_from_table(identifier.this)
                    identifier.set("table_name", identifier.this)
                    identifier.set("reference_table_name", identifier.this)
                    identifier_unaliased = True
                    continue
                except NoSuchTableError:
                    pass

                for alias_or_name, table_expr in scope.sources.items():
                    if alias_or_name.lower() == identifier.this.lower():
                        if isinstance(table_expr, sqlglot.expressions.Table):
                            identifier.set("table_name", table_expr.name)
                            identifier.set("reference_table_name", table_expr.name)
                            identifier_unaliased = True
                            break
                        elif isinstance(table_expr, sqlglot.optimizer.scope.Scope):
                            col_name = identifier.parent.args['this'].this
                            subquery_selects = table_expr.expression.expressions
                            for subquery_select in subquery_selects:
                                if isinstance(subquery_select, sqlglot.expressions.Alias):
                                    subquery_select = subquery_select.this
                                if isinstance(subquery_select, sqlglot.expressions.Column):
                                    if subquery_select.args['this'].this.lower() == col_name.lower():
                                        identifier.set("reference_table_name",
                                                       subquery_select.args['table'].args['table_name'])
                            if "table_name" not in identifier.args and "reference_table_name" not in identifier.args:
                                identifier_unaliased = False
                                break
                        else:
                            ...
                    else:
                        ...

                if identifier_unaliased == False:
                    self.unaliased = False
                    return

        self.unaliased = True

    def _unalias_check(self) -> None:
        """Upstream debug-only assertion; inert since ``debugging`` is False."""
        if debugging:
            root = self.scope_root
            for scope in root.traverse():
                for identifier in scope.find_all(sqlglot.expressions.Identifier):
                    if identifier.arg_key != 'table':
                        continue
                    if 'table_name' not in identifier.args:
                        raise Exception

    def get_used_columns(self) -> Dict[str, List[str]]:
        if not self.unaliased:
            return {}
        used_columns = {}
        try:
            for col_expr in self.parsed.find_all(sqlglot.expressions.Column):
                table = col_expr.args['table'].args['table_name']
                column = col_expr.args['this'].this
                if table not in used_columns:
                    used_columns[table] = set()
                used_columns[table].add(column)
        except Exception:
            used_columns = {}
        for table in used_columns:
            used_columns[table] = list(used_columns[table])
        return used_columns

    def make_fake_replace(self, new, old) -> None:
        new = sqlglot.expressions.column(new.args['this'].this, new.args['table'].this, copy=False)
        self.fake_mapping.append((new, old, self.execution_result))
        old.replace(new)

    def restore_fake_replace(self) -> None:
        while self.fake_mapping:
            new, old, _ = self.fake_mapping.pop()
            new.replace(old)
