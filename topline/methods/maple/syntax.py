"""MapleRepair rule layer, part 1: RepairerBase + syntax repairers.

Ported from NL2SQL_Error_Empirical/MapleRepair (repairer_base.py, syntax/Arith_ops.py,
syntax/function_hallucination.py, syntax/misc.py). The upstream gold-accounting
bookkeeping (detect_update/repair_update with ``originalres``) is a no-op here:
upstream runs with ``evaluation=False`` so that accounting never fires anyway, and
comparison harness records decisions in its own trace. File logging is likewise replaced by the
harness trace. Decision logic is verbatim.
"""
import re
from abc import ABC, abstractmethod
from enum import Enum
from sqlite3 import OperationalError

import sqlglot.expressions as sqlglot_expressions

from topline.methods.maple.prompts import (
    _bind_dialect,
)
from topline.methods.maple.support import (
    DBs, SQL, SQLite_Dialects,
)

_bind_dialect(SQLite_Dialects)


class Table_Identifier_Type:
    NAME = 1
    ALIAS = 2
    EMPTY = 3


class RepairerBase(ABC):
    def __init__(self):
        self.exception_case = []
        self.table_identifier_type = None

    @abstractmethod
    def detect(self, sql: SQL, gold_sql: str, db_id: str, originalres) -> bool:
        pass

    @abstractmethod
    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres):
        pass

    def detect_update(self, *unused):
        """Upstream gold accounting; disabled (evaluation=False semantics)."""

    def repair_update(self, *unused):
        pass

    def exception_case_update(self, sql: SQL, gold_sql, db_id, originalres):
        self.exception_case.append((sql, gold_sql, db_id, originalres))

    def logging(self, *unused):
        """Upstream per-file JSON logging; the harness trace supersedes it."""

    def fake_repair(self, sql: SQL, scope, error_tc: dict) -> SQL:
        """Remove the error by randomly replacing the error part with an in-schema column,
        so the same error is not looped on while the LLM prompt carries the original."""
        try:
            db = DBs[sql.db_id]
            column_exp = self.get_error_column_expr(scope, error_tc)
            join_parent = column_exp.find_ancestor(sqlglot_expressions.Join)
            if join_parent is not None:
                # Column is used as part of ON condition, carefully replace!
                table_alias_or_name = column_exp.args['table'].alias_or_name
                table_name = scope.sources[table_alias_or_name].this.this
                new_column: str = list(db.get_columns_from_table(table_name).keys())[0]
                sql.make_fake_replace(
                    sqlglot_expressions.column(new_column, table_alias_or_name),
                    column_exp
                )
                sql.partial_update()
            else:
                for alias_or_name, expr in scope.sources.items():
                    if isinstance(expr, sqlglot_expressions.Table):
                        new_table_identifier = alias_or_name
                        new_table = expr.name
                new_column: str = list(db.get_columns_from_table(new_table).keys())[0]
                sql.make_fake_replace(
                    sqlglot_expressions.column(new_column, new_table_identifier),
                    column_exp
                )
                sql.partial_update()
        except BaseException:
            ...
        return sql

    def get_error_column_expr(self, scope, error_tc: dict):
        for column in scope.expression.find_all(sqlglot_expressions.Column):
            if column.args['this'].this == error_tc['column_name']:
                if self.table_identifier_type == Table_Identifier_Type.EMPTY:
                    return column
                elif self.table_identifier_type in (Table_Identifier_Type.NAME, Table_Identifier_Type.ALIAS):
                    if 'table' in column.args and column.args['table'].this == error_tc['table_identifier']:
                        return column
        ...



# ------------------------------------------------------------- syntax: arith ---
operator_dict = {
    'DIVIDE': '/',
    'MULTIPLY': '*',
    'SUBTRACT': '-',
    'ADD': '+'
}


def arith_ops_detect(sql: str, db_id: str = None) -> bool:
    return re.findall(r"(DIVIDE|MULTIPLY|SUBTRACT|ADD)\((.*),\s*(.*)\)", sql, flags=re.IGNORECASE) != []


def arith_ops_repair(sql: str, db_id: str = None) -> str:
    new_sql = sql
    while arith_ops_detect(new_sql):
        match = re.search("(SUBTRACT|MULTIPLY|ADD|DIVIDE)", new_sql, re.IGNORECASE)
        match_end = match.end()
        stack = []
        op_start = match.start()
        ops_range = [-1, -1]    # sql[ops_range[0]:ops_range[1]] <==> [ops_range[0], ops_range[1])
        for i, c in enumerate(new_sql):
            if i < match_end:
                continue
            if c == '(':
                if len(stack) == 0:
                    ops_range[0] = i + 1
                stack.append((i, c))
            elif c == ')':
                stack.pop()
                if len(stack) == 0:
                    ops_range[1] = i
                    break
        stack = []
        target_comma_i = -1
        for i, c in enumerate(new_sql):
            if i < ops_range[0]:
                continue
            elif i >= ops_range[1]:
                break
            if c == '(':
                stack.append((i, c))
            elif c == ')':
                stack.pop()
            elif c == ',':
                if len(stack) == 0:
                    target_comma_i = i
                    break
        assert target_comma_i != -1
        left = new_sql[ops_range[0]:target_comma_i].strip()
        right = new_sql[target_comma_i + 1:ops_range[1]].strip()
        whole_op_expression = new_sql[op_start:ops_range[1] + 1]

        new_sql = new_sql.replace(whole_op_expression,
                                  f"(({left}) {operator_dict[match.group().upper()]} ({right}))")
    assert not arith_ops_detect(new_sql)    # in case of recursive ops.
    return new_sql


class Arith_Ops_Repairer(RepairerBase):
    """target to Text-to-SQL error: **Function Hallucination (Arith)**"""

    def detect(self, sql: SQL, sql_gold: str, db_id: str, originalres) -> bool:
        return arith_ops_detect(sql.statement)

    def repair(self, sql: SQL, sql_gold: str, db_id: str, originalres):
        before = sql.statement
        try:
            new_sql_statement = arith_ops_repair(sql.statement)
        except Exception as e:
            self.exception_case.append((sql.statement, db_id, e))
            self.logging(sql.question_id, before, sql.statement, False, {"Exception": str(e)})
            return sql, originalres
        res, errmsg = DBs[db_id].execution_match(new_sql_statement, sql_gold)
        sql.update(new_sql_statement, "Arith_Ops_Repairer", errmsg)

        self.logging(sql.question_id, before, sql.statement, False, {})
        return sql, res


# ---------------------------------------------------- syntax: date function ---


class ErrorType(Enum):
    NO_SUCH_FUNCTION_DATE = 1
    NO_SUCH_FUNCTION_MONTH = 2
    NO_SUCH_FUNCTION_YEAR = 3


error_pattern = {
    re.compile(r'no such function: date', re.I): ErrorType.NO_SUCH_FUNCTION_DATE,
    re.compile(r'no such function: month', re.I): ErrorType.NO_SUCH_FUNCTION_MONTH,
    re.compile(r'no such function: year', re.I): ErrorType.NO_SUCH_FUNCTION_YEAR
}


class Date_Function_Hallucination_Repairer(RepairerBase):
    """target to Text-to-SQL error: **Function Hallucination (Date)**"""

    def __init__(self):
        super().__init__()
        self.error_type: ErrorType = None

    def replace_date(self, column: str) -> str:
        return f'STRFTIME(\'%d\', {column})'

    def replace_month(self, column: str) -> str:
        return f'STRFTIME(\'%m\', {column})'

    def replace_year(self, column: str) -> str:
        return f'STRFTIME(\'%Y\', {column})'

    def replace_date_month_year(self, sql: str, error_type: ErrorType) -> str:
        if error_type == ErrorType.NO_SUCH_FUNCTION_DATE:
            corrected_sql = re.sub(r'DATE\((.*?)\)', lambda x: self.replace_date(x.group(1)), sql, flags=re.I)
        elif error_type == ErrorType.NO_SUCH_FUNCTION_MONTH:
            corrected_sql = re.sub(r'MONTH\((.*?)\)', lambda x: self.replace_month(x.group(1)), sql, flags=re.I)
        elif error_type == ErrorType.NO_SUCH_FUNCTION_YEAR:
            corrected_sql = re.sub(r'YEAR\((.*?)\)', lambda x: self.replace_year(x.group(1)), sql, flags=re.I)
        else:
            return sql

        # check if the date is compared with a number; add quotes to make it a string
        # (upstream passes re.I positionally, which Python binds to ``count`` —
        # harmless here: replace_* always emit uppercase STRFTIME; kept verbatim)
        if re.search(r'STRFTIME\(.*\)\s?(>|<|>=|<=|=|!=)\s*(\d+)', corrected_sql, re.IGNORECASE):
            corrected_sql = re.sub(r'(STRFTIME\(.*\)\s?)(>|<|>=|<=|=|!=)\s*(\d+)',
                                   lambda x: f'{x.group(1)}{x.group(2)} \'{x.group(3)}\'',
                                   corrected_sql, re.IGNORECASE)
        return corrected_sql

    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres):
        before = sql.statement
        try:
            new_sql_statement = self.replace_date_month_year(sql.statement, self.error_type)
        except Exception as e:
            self.exception_case.append((sql, db_id, e))
            self.logging(sql.question_id, before, sql.statement, False, {"Exception": str(e)})
            return sql, originalres

        res, errmsg = DBs[db_id].execution_match(new_sql_statement, gold_sql)
        sql.update(new_sql_statement, "Date_Function_Hallucination_Repairer", errmsg)

        self.logging(sql.question_id, before, sql.statement, False, {})
        return sql, res

    def detect(self, sql: SQL, gold_sql: str, db_id: str, originalres) -> bool:
        try:
            sql.is_executable()
            error = None
        except OperationalError as oe:
            error = str(oe)

        res = False
        if error is not None:
            for pattern, error_type in error_pattern.items():
                if pattern.match(error):
                    self.error_type = error_type
                    res = True
                    break
        self.detect_update(sql, gold_sql, db_id, res, originalres)
        return res


# --------------------------------------------------------- syntax: misc ---
class Misc_Execution_Failure_Repairer(RepairerBase):
    """Catches execution failures no other syntax repairer handled: restore fake
    replacements, then leave a placeholder hint so the LLM trigger point fires."""

    def detect(self, sql: SQL, sql_gold: str, db_id: str, originalres) -> bool:
        detect = True

        if sql.fake_mapping:
            err_msg = []
            for _, _, e in sql.fake_mapping:
                err_msg.append(e)
            err_msg = '\n'.join(err_msg)

            sql.restore_fake_replace()
            sql.partial_update()

            if err_msg:
                sql.execution_result = err_msg
            assert not sql.executable

        if sql.executable:
            detect = False

        self.detect_update(sql, sql_gold, db_id, detect, originalres)
        return detect

    def repair(self, sql: SQL, sql_gold: str, db_id: str, originalres):
        # placeholder to make sure assertion not fail
        sql.repair_prompt.add("\n")

        self.logging(sql.question_id, sql.statement, sql.statement, True, {})
        return sql, originalres
