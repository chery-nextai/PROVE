"""MapleRepair logic / semantic / output-align layer.

Ported verbatim from NL2SQL_Error_Empirical/MapleRepair (logic/Cast.py,
logic/check_equal.py, logic/null_exclude.py, semantic/suspicious.py,
output_aligner/{Subquery_MINMAX,Output_Format_Hallucination,Order_Select}.py).
Two adapted spots, both documented inline:

- Equal_Repairer patches ``sqlglot.Expression.dfs``/``transform`` globally.
  Upstream guards reuse with ``functools.cache`` and restores the patch by hand,
  leaking it whenever the statement fails to parse. Here the patch is restored in
  a ``finally`` block and the (detected, repaired) pair is memoised on the
  repairer instance, matching the ``cache_sql`` pattern of Div_Cast/Null_Value.
- Gold accounting (``detect_update``/``repair_update`` with ``originalres``) is a
  no-op: upstream runs with ``evaluation=False`` so it never fires anyway.
"""
from copy import deepcopy
from enum import Enum
from typing import Iterator, List, Optional, Tuple

import sqlglot
import sqlglot.expressions
from sqlglot.expressions import cast
from sqlglot.optimizer.scope import build_scope, find_all_in_scope

from topline.methods.maple.prompts import (
    Empty_Result_Prompt, Only_Single_NULL_Prompt,
    Order_Select_Prompt, Output_Format_Hallucination_Prompt, Subquery_MINMAX_Prompt,
)
from topline.methods.maple.syntax import RepairerBase
from topline.methods.maple.support import DBs, SQL, SQLite_Dialects


# ------------------------------------------------------- logic: div cast ---
def cast_repair(sql: SQL) -> Tuple[str, bool]:
    """
    Returns:
        str: repaired sql if detected else original sql
        bool: Whether given sql is detected.
    """
    db = DBs[sql.db_id]
    _sql = deepcopy(sql)

    def valid_div(left, right):
        for operand in (left, right):
            if isinstance(operand, sqlglot.expressions.Paren):
                operand = operand.this

            if isinstance(operand, sqlglot.expressions.Cast):
                return True
            elif isinstance(operand, sqlglot.expressions.Column):
                table = operand.args['table'].args['reference_table_name']
                column = operand.args['this'].this
                column_info = db.get_column_info(table, column)
                column_type = column_info['type'].upper()
                if column_type in ("FLOAT", "REAL"):
                    return True
                elif column_type in ("INT", "INTEGER"):
                    pass
                else:
                    pass
            elif isinstance(operand, sqlglot.expressions.Mul):
                operand_left = operand.left
                operand_right = operand.right
                for sub_operand in (operand_left, operand_right):
                    if isinstance(sub_operand, sqlglot.expressions.Literal) and '.' in sub_operand.this:
                        return True
            else:
                pass
        return False

    for div_node in _sql.parsed.find_all(sqlglot.expressions.Div):
        left = div_node.left
        right = div_node.right

        if valid_div(left, right):
            continue

        cast_node = cast(div_node.left, sqlglot.expressions.DataType.build('float', 'sqlite'))
        div_node.left.replace(cast_node)
        same, errmsg = db.execution_match(sql.parsed.sql(dialect=SQLite_Dialects),
                                          _sql.parsed.sql(dialect=SQLite_Dialects), True)
        if not same:
            return _sql.parsed.sql(dialect=SQLite_Dialects), True

    return sql.parsed.sql(dialect=SQLite_Dialects), False


class Div_Cast_Repairer(RepairerBase):
    """
        target to Text-to-SQL error: **Missing CAST**
    """
    def __init__(self):
        super().__init__()
        self.cache_sql: str = None

    def detect(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> bool:
        if not sql.unaliased:
            return False
        self.cache_sql, detected = cast_repair(sql)
        self.detect_update(sql, gold_sql, db_id, detected, originalres)
        return detected

    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> Tuple[SQL, int]:
        db = DBs[db_id]
        before = sql.statement
        new_sql_statement = self.cache_sql

        res, errmsg = db.execution_match(new_sql_statement, gold_sql)
        sql.update(new_sql_statement, "Div_Cast_Repairer", errmsg)

        self.logging(sql.question_id, before, sql.statement, False, {})
        self.repair_update(sql, gold_sql, db_id, originalres, res)
        return sql, res


# ------------------------------------------------------- logic: equal in ---
def postorder_dfs(
    self, prune: Optional[object] = None
) -> Iterator[sqlglot.expressions.Expression]:
    """Upstream check_equal.postorder_dfs (the ``prune`` argument is ignored
    there as well)."""
    stack = [self]
    while stack:
        node = stack.pop()
        if node != None:
            stack.append(node)
            stack.append(None)
            for v in node.iter_expressions(reverse=True):
                stack.append(v)
        else:
            node = stack.pop()
            yield node


def transform(self, fun, *args, copy: bool = True, **kwargs) -> sqlglot.expressions.Expression:
    """Upstream check_equal.transform: a transform driven by the postorder dfs."""
    root = None
    new_node = None

    for node in (self.copy() if copy else self).dfs(prune=lambda n: n is not new_node):
        parent, arg_key, index = node.parent, node.arg_key, node.index
        new_node = fun(node, *args, **kwargs)

        if parent:
            parent.set(arg_key, new_node, index)
        else:
            root = new_node

    assert root
    return root.assert_is(sqlglot.expressions.Expression)


def execute_subquery(query: str, db_id: str, idx) -> list:
    db = DBs[db_id]
    try:
        result: list = db.execute_query(query, 2, idx)
    except Exception:
        return []
    return result


def transformer(node, db, res, idx) -> sqlglot.expressions.Expression:
    if isinstance(node, sqlglot.expressions.EQ) and isinstance(node.expression, sqlglot.expressions.Subquery):
        result = execute_subquery(node.expression.this.sql(dialect=SQLite_Dialects), db, idx)
        if len(result) > 1:
            res[0] = True
            return sqlglot.expressions.In(this=node.this, query=node.expression)
    return node


def run_patching(sql: SQL, db_id: str) -> Tuple[bool, object]:
    """Upstream check_equal.run_patching without functools.cache; the global
    sqlglot patch is restored in a ``finally`` block (upstream leaks the patch
    whenever ``sql.parsed`` is None)."""
    res: list = [False]
    origin_dfs = sqlglot.expressions.Expression.dfs
    origin_transform = sqlglot.expressions.Expression.transform

    sqlglot.expressions.Expression.dfs = postorder_dfs
    sqlglot.expressions.Expression.transform = transform

    try:
        if sql.parsed is None:
            return (False, sql.statement)

        expression = sql.parsed.copy()

        repaired_expression = expression.transform(transformer, db_id, res, sql.question_id)

        return (res[0], repaired_expression.sql(dialect=SQLite_Dialects))
    finally:
        sqlglot.expressions.Expression.dfs = origin_dfs
        sqlglot.expressions.Expression.transform = origin_transform


class Equal_Repairer(RepairerBase):
    """
        target to Text-to-SQL error: ** Using = instead of IN **
    """
    def __init__(self):
        super().__init__()
        self.cache_sql = None

    def detect(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> bool:
        detected, repaired = run_patching(sql, db_id)
        self.cache_sql = repaired
        self.detect_update(sql, gold_sql, db_id, detected, originalres)
        return detected

    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> Tuple[SQL, int]:
        before = sql.statement
        try:
            new_sql_statement = self.cache_sql
        except Exception as e:
            self.exception_case.append((sql, db_id, e))
            self.logging(sql.question_id, before, sql.statement, False, {"Exception": str(e)})
            return sql, originalres
        res, errmsg = DBs[db_id].execution_match(new_sql_statement, gold_sql)
        sql.update(new_sql_statement, "Equal_Repairer", errmsg)

        self.logging(sql.question_id, before, sql.statement, False, {})
        self.repair_update(sql, gold_sql, db_id, originalres, res)
        sql._unalias_check()
        return sql, res


# --------------------------------------------------- logic: null exclude ---
def extract_min_agg_columns(query: sqlglot.optimizer.scope.Scope) -> List[sqlglot.expressions.Column]:
    min_agg_columns = []
    try:
        for min_agg in find_all_in_scope(query.expression, sqlglot.expressions.Min):
            if isinstance(min_agg.this, sqlglot.expressions.Column):
                min_agg_columns.append(min_agg.this)

    except Exception:
        pass
    return min_agg_columns


def extract_orderby_columns(query: sqlglot.optimizer.scope.Scope) -> List[sqlglot.expressions.Column]:
    orderby_columns = []
    try:
        for orderby in find_all_in_scope(query.expression, sqlglot.expressions.Order):
            for expression in orderby.expressions:
                if isinstance(expression.this, sqlglot.expressions.Column) and expression.args['desc'] == False:
                    orderby_columns.append(expression.this)

    except Exception:
        pass
    return orderby_columns


def generate_is_not_null_clause(table: str, col: str):
    '''
    Brief:
        Generate the SQL clause for checking the column is not null

    Args:
        table (str): the table name
        col (str): the column name
    '''
    if table == '':
        raise ValueError('Table name is empty, Make sure the column is properly qualified')
    return f'`{table}`.`{col}` IS NOT NULL'


def add_not_null_exclude(sql: sqlglot.expressions.Expression, db_id: str) -> Tuple[str, bool]:
    '''
    Brief:
        Add the NOT NULL clause to Null Value sensitive SQL

    Args:
        sql (str): the SQL statement
        db_id (str): the database id

    Returns:
        str: the new SQL statement with potential NOT NULL clauses
        bool: whether the NOT NULL clause is added
    '''

    detected: bool = False
    may_detect: bool = False
    original_sql = deepcopy(sql)

    root = build_scope(sql)
    for scope in root.traverse():
        where_clause = []

        node = scope.expression
        # extract the columns in the MIN aggregation
        min_agg_columns = extract_min_agg_columns(scope)
        # extract the columns in the ORDER BY clause
        orderby_columns = extract_orderby_columns(scope)

        for col in min_agg_columns:
            where_clause.append(generate_is_not_null_clause(col.table, col.name))

        for col in orderby_columns:
            where_clause.append(generate_is_not_null_clause(col.table, col.name))

        where_clause = list(set(where_clause))

        if where_clause:
            may_detect = True

        for clause in where_clause:
            node = node.where(clause, copy=False, dialect=SQLite_Dialects)

    if not may_detect:
        return None, False

    # Check the execution result (upstream note): keep only when the guarded query
    # returns a different (non-empty) result set than the original.
    db = DBs[db_id]
    matched, errmsg = db.execution_match(sql.sql(dialect=SQLite_Dialects),
                                         original_sql.sql(dialect=SQLite_Dialects), True)
    if matched == 0:
        detected = True

    return sql.sql(dialect=SQLite_Dialects), detected


class Null_Value_Repairer(RepairerBase):
    """
        target to Text-to-SQL error: **Ascending Sort with NULL Value**
    """
    def __init__(self):
        super().__init__()
        self.cache_sql: str = None

    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> Tuple[SQL, int]:
        before = sql.statement
        corrected_sql = self.cache_sql

        res, errmsg = DBs[db_id].execution_match(corrected_sql, gold_sql)
        sql.update(corrected_sql, "Null_Value_Repairer", errmsg)

        self.logging(sql.question_id, before, sql.statement, False, {})
        self.repair_update(sql, gold_sql, db_id, originalres, res)
        return sql, res

    def detect(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> bool:
        '''
        *** Need Clarification ***
        Not indicator for the error for null value error
        '''
        self.cache_sql = None
        try:
            self.cache_sql, res = add_not_null_exclude(sql.parsed.copy(), sql.db_id)
        except Exception:
            return False
        self.detect_update(sql, gold_sql, db_id, res, originalres)
        return res


# -------------------------------------------------- semantic: suspicious ---
class Suspicious_Type(Enum):
    Empty_Result = 1
    Only_Single_NULL = 2


class Suspicious_Repairer(RepairerBase):
    def __init__(self, debug: bool = False):
        super().__init__()
        self.debug: bool = debug
        self.empty_prompt = Empty_Result_Prompt()
        self.single_null_prompt = Only_Single_NULL_Prompt()
        self.suspicious_type: Suspicious_Type = None

        self.empty_success_detected = []
        self.single_null_success_detected = []
        self.empty_false_detecting = []
        self.single_null_false_detecting = []

    def detect(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> bool:
        if not sql.executable:
            self.suspicious_type = None
            return False
        if sql.repair_prompt:
            # This is not suspicious. SQL has repair_prompt is incorrect than suspicious.
            self.suspicious_type = None
            return False
        try:
            sql_result = sql.execute(2)
        except BaseException:
            return False
        if len(sql_result) == 0:
            # empty return
            self.suspicious_type = Suspicious_Type.Empty_Result
            self.detect_update(sql, gold_sql, db_id, True, originalres)
            # additional logging
            if originalres == 1:
                self.empty_false_detecting.append(
                    (sql.question_id, sql.statement, gold_sql, db_id, originalres)
                )
            else:
                self.empty_success_detected.append(
                    (sql.question_id, sql.statement, gold_sql, db_id, originalres)
                )
            return True
        elif len(sql_result) == 1:
            if sql_result[0][0] is None:
                # just return NULL
                self.suspicious_type = Suspicious_Type.Only_Single_NULL
                self.detect_update(sql, gold_sql, db_id, True, originalres)
                # additional logging
                if originalres == 1:
                    self.single_null_false_detecting.append(
                        (sql.question_id, sql.statement, gold_sql, db_id, originalres)
                    )
                else:
                    self.single_null_success_detected.append(
                        (sql.question_id, sql.statement, gold_sql, db_id, originalres)
                    )
                return True
        return False

    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> Tuple[SQL, int]:
        if self.suspicious_type == Suspicious_Type.Empty_Result:
            prompt = self.empty_prompt.get_prompt()
            sql.repair_prompt.add(prompt)
            details = {"type": "Empty Result"}
        elif self.suspicious_type == Suspicious_Type.Only_Single_NULL:
            prompt = self.single_null_prompt.get_prompt()
            sql.repair_prompt.add(prompt)
            details = {"type": "Only Single NULL Result"}

        self.logging(sql.question_id, sql.statement, sql.statement, True, details)
        return sql, originalres


# ----------------------------------------------- output aligner: min/max ---
class Subquery_MINMAX_Repairer(RepairerBase):
    """
        target to Text-to-SQL error: ** Extreme Value Selection Ambiguity **
    """
    def __init__(self):
        super().__init__()
        self.llm_prompt = Subquery_MINMAX_Prompt()

    def detect(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> bool:
        if sql.parsed is None:
            return False
        if not sql.qualified:
            return False
        if not sql.unaliased:
            return False

        detect = False
        for subquery_exp in sql.parsed.find_all(sqlglot.expressions.Subquery):
            select_exp = subquery_exp.this
            if len(select_exp.expressions) != 1:
                break
            exp = select_exp.expressions[0]
            if isinstance(exp, sqlglot.expressions.Alias):
                exp = exp.this
            if isinstance(exp, (sqlglot.expressions.Max, sqlglot.expressions.Min)):
                detect = True
                break

        if sql.partial_result is not None:
            if len(sql.partial_result) <= 1:
                detect = False
        else:
            res = sql.execute(2)
            if len(res) <= 1:
                detect = False

        self.detect_update(sql, gold_sql, db_id, detect, originalres)
        return detect

    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> Tuple[SQL, int]:
        prompt = self.llm_prompt.get_prompt()
        sql.repair_prompt.add(prompt)

        self.logging(sql.question_id, sql.statement, sql.statement, True, {})
        return sql, originalres


# ------------------------------ output aligner: output format hallucination ---
class Output_Format_Hallucination_Repairer(RepairerBase):
    """
        target to Text-to-SQL error: ** Output Format Hallucination: || ' ' ||**
    """
    def __init__(self):
        super().__init__()
        self.llm_prompt = Output_Format_Hallucination_Prompt()

    def detect(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> bool:
        if sql.parsed is None:
            return False
        if not sql.qualified:
            return False
        if not sql.unaliased:
            return False

        detect = False
        if isinstance(sql.parsed, sqlglot.expressions.Select):
            for select_exp in sql.parsed.expressions:
                if isinstance(select_exp, sqlglot.expressions.Alias):
                    select_exp = select_exp.this
                if isinstance(select_exp, sqlglot.expressions.DPipe):
                    detect = True
                    break

        self.detect_update(sql, gold_sql, db_id, detect, originalres)
        return detect

    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> Tuple[SQL, int]:
        prompt = self.llm_prompt.get_prompt()
        sql.repair_prompt.add(prompt)

        self.logging(sql.question_id, sql.statement, sql.statement, True, {})
        return sql, originalres


# ------------------------------------------------- output aligner: order ---
class Order_Select_Repairer(RepairerBase):
    """
        target to Text-to-SQL error: ORDER BY alias with multi-column select
    """
    def __init__(self):
        super().__init__()
        self.llm_prompt = Order_Select_Prompt()

    def detect(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> bool:
        if sql.parsed is None:
            return False
        if not sql.qualified:
            return False
        if not sql.unaliased:
            return False

        detected = False

        parsed: sqlglot.expressions.Expression = sql.parsed

        if not isinstance(parsed, sqlglot.expressions.Select):
            detected = False
            self.detect_update(sql, gold_sql, db_id, detected, originalres)
            return detected

        select_list = parsed.args['expressions']
        if 'order' in parsed.args and parsed.args['order'] and len(select_list) > 1:
            alias_maps = {}
            for select_exp in select_list:
                if isinstance(select_exp, sqlglot.expressions.Alias):
                    alias_maps[select_exp.args['alias'].this] = select_exp.args['this']
                elif isinstance(select_exp, sqlglot.expressions.Column):
                    ...
                else:
                    ...
            ordered_list = parsed.args['order'].expressions
            for ordered_exp in ordered_list:
                # SQL._update_parse replaces non-existent quoted columns (e.g. ORDER
                # BY alias) with Literal.string(), so ordered_exp.args['this'] may be
                # a Literal (this=str) instead of a Column (this=Identifier).
                ordered_this = ordered_exp.args.get('this')
                if isinstance(ordered_this, sqlglot.expressions.Column):
                    name = ordered_this.this.this if hasattr(ordered_this.this, 'this') else ordered_this.this
                elif isinstance(ordered_this, sqlglot.expressions.Literal):
                    name = ordered_this.this
                else:
                    continue
                if name in alias_maps:
                    detected = True
            ...

        self.detect_update(sql, gold_sql, db_id, detected, originalres)
        return detected

    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> Tuple[SQL, int]:
        prompt = self.llm_prompt.get_prompt()
        sql.repair_prompt.add(prompt)

        self.logging(sql.question_id, sql.statement, sql.statement, True, {})
        return sql, originalres
