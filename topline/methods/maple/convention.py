"""MapleRepair convention layer: the 5 rule components.

Ported verbatim from NL2SQL_Error_Empirical/MapleRepair/convention/
{date_time_format,Inconsistent_Cond,Inconsistent_Join,Inconsistent_IN,
Comparison_Misuse}.py.

Fidelity notes (upstream behaviour deliberately preserved):
- The transformer leaves ``table_name`` uninitialised when the compared column
  carries no table qualifier; the resulting NameError is swallowed by the
  surrounding ``except`` — preserved.
- The BETWEEN/time branch references the undefined ``corrected_literal`` (upstream
  date_time_format.py L139) and therefore always fails into ``except: pass``;
  the time BETWEEN fix is silently inert upstream — preserved.
- Upstream schema dicts only carry a ``date_format``/``time_format`` key once a
  format was actually identified. The support layer pre-seeds those keys with
  ``None``, so the Inconsistent_Cond skip check is written as ``is not None``
  (equivalent membership semantics).
- ``Inconsistent_IN`` caches the offending pair as a string in one branch but
  appends the expression elsewhere; ``repair`` filters non-In entries, so both
  paths behave the same — preserved.
- Exception detail ``print``s are replaced by the harness trace.
"""
import difflib
import re
from datetime import datetime
from typing import Dict, List, Set, Tuple

import sqlglot
import sqlglot.expressions

from topline.methods.maple.prompts import (
    Comparison_Misuse_Prompt, Inconsistent_IN_Prompt, Inconsistent_Join_Prompt,
    Value_Specification_Prompt,
)
from topline.methods.maple.syntax import RepairerBase
from topline.methods.maple.support import (
    DBs, SQL, DATE_FORMATS, TIME_FORMATS, FunctionTimedOut,
)


# ------------------------------------------------- convention: date time ---
class Date_Time_Format_Repairer(RepairerBase):
    '''
        target to Text-to-SQL error: **Date Format Issue**

        1. Find the binary operator that use column in date type as its operand

        2. Check if the corresponding operand(literal) is in format that unaligned with column's format

        3. replace it with correct format
    '''
    def __init__(self):
        super().__init__()
        self.comparator = [
            sqlglot.expressions.EQ,
            sqlglot.expressions.NEQ,
            sqlglot.expressions.GT,
            sqlglot.expressions.GTE,
            sqlglot.expressions.LT,
            sqlglot.expressions.LTE,
            sqlglot.expressions.In,
        ]
        self.detected = False

    def alter_date_time_format(self, literal: str, target_format: Tuple[str, str]) -> str:
        '''
        Brief:
            Alter the date/time format to the correct format

        Args:
            literal (str): the original date/time literal
            target_format (str): the target date/time format

        Returns:
            str: the altered date/time literal
        '''
        regex_format, datetime_format = target_format
        for pattern, date_format in DATE_FORMATS + TIME_FORMATS:
            match = re.match(pattern, literal)
            if match:
                parsed_date = datetime.strptime(literal, date_format)
                formatted_literal = parsed_date.strftime(datetime_format)
                if date_format[-2:] == '%f':
                    formatted_literal = formatted_literal[:-3]
                if regex_format == r'(\d{1}):(\d{2}).(\d{3})':
                    formatted_literal = formatted_literal[1:]
                return formatted_literal

        return literal

    def transformer(self, node, db) -> sqlglot.expressions.Expression:
        """ check if the date literal is in the correct format
        correct it if it mismatch with the column's date format

        Args:
            node (sqlglot.exp): sub-expression
            db (str): database id

        Returns:
            sqlglot.Expression: the corrected expression
        """

        # binary operator
        if type(node) in self.comparator \
            and isinstance(node.expression, sqlglot.expressions.Literal) \
            and isinstance(node.this, sqlglot.expressions.Column):
            try:
                table: str = None
                column: str = None
                if node.this.table is not None:
                    table_name = node.this.args['table'].args['table_name']
                if node.this.this is not None:
                    column_name = node.this.name

                date_format = DBs[db].get_column_info(table_name, column_name).get('date_format', None)
                time_format = DBs[db].get_column_info(table_name, column_name).get('time_format', None)

                if date_format is not None:
                    corrected_literal = self.alter_date_time_format(node.expression.name, date_format)
                    literal = sqlglot.expressions.Literal(this=corrected_literal, is_string=True)
                    new_node = type(node)(this=node.this, expression=literal)

                    self.detected = self.detected or corrected_literal != node.expression.name
                    return new_node

                if time_format is not None:
                    corrected_literal = self.alter_date_time_format(node.expression.name, time_format)
                    literal = sqlglot.expressions.Literal(this=corrected_literal, is_string=True)
                    new_node = type(node)(this=node.this, expression=literal)

                    self.detected = self.detected or corrected_literal != node.expression.name
                    return new_node
            except Exception:
                pass

        # BETWEEN operator
        if isinstance(node, sqlglot.expressions.Between) \
            and isinstance(node.this, sqlglot.expressions.Column) \
            and isinstance(node.args['low'], sqlglot.expressions.Literal) \
            and isinstance(node.args['high'], sqlglot.expressions.Literal):
            try:
                table: str = None
                column: str = None
                if node.this.table is not None:
                    table_name = node.this.args['table'].args['table_name']
                if node.this.this is not None:
                    column_name = node.this.name

                date_format = DBs[db].get_column_info(table_name, column_name).get('date_format', None)
                time_format = DBs[db].get_column_info(table_name, column_name).get('time_format', None)

                if date_format is not None:
                    corrected_low = self.alter_date_time_format(node.args['low'].name, date_format)
                    corrected_high = self.alter_date_time_format(node.args['high'].name, date_format)
                    low_literal = sqlglot.expressions.Literal(this=corrected_low, is_string=True)
                    high_literal = sqlglot.expressions.Literal(this=corrected_high, is_string=True)
                    new_node = sqlglot.expressions.Between(this=node.this, low=low_literal, high=high_literal)

                    self.detected = self.detected or corrected_low != node.args['low'].name or corrected_high != node.args['high'].name

                    return new_node

                if time_format is not None:
                    corrected_low = self.alter_date_time_format(node.args['low'].name, time_format)
                    corrected_high = self.alter_date_time_format(node.args['high'].name, time_format)
                    low_literal = sqlglot.expressions.Literal(this=corrected_low, is_string=True)
                    # upstream references the undefined ``corrected_literal`` here and
                    # always falls into ``except: pass``; kept verbatim.
                    high_literal = sqlglot.expressions.Literal(this=corrected_literal, is_string=True)
                    new_node = sqlglot.expressions.Between(this=node.this, low=low_literal, high=high_literal)

                    self.detected = self.detected or corrected_low != node.args['low'].name or corrected_high != node.args['high'].name

                    return new_node
            except Exception:
                pass

        return node

    def do_check(self, sql: sqlglot.expressions.Expression, db_id: str) -> Tuple[str, bool]:
        repaired_expression = sql.transform(self.transformer, db_id)
        return str(repaired_expression), self.detected

    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> Tuple[SQL, int]:
        if sql.parsed is None \
            or not sql.qualified \
            or not sql.unaliased:
            return sql, originalres

        before = sql.statement
        self.detected = False
        try:
            new_sql_statement, _ = self.do_check(sql.parsed, db_id)
        except Exception as e:
            self.exception_case.append((sql, db_id, e))
            self.logging(sql.question_id, sql.statement, sql.statement, False, {"Exception": str(e)})
            return sql, originalres

        res, errmsg = DBs[db_id].execution_match(new_sql_statement, gold_sql)
        sql.update(new_sql_statement, "Date_Format_Repairer", errmsg)

        self.logging(sql.question_id, sql.statement, sql.statement, False, {})
        self.repair_update(sql, gold_sql, db_id, originalres, res)
        return sql, res

    def detect(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> bool:
        if sql.parsed is None \
            or not sql.qualified \
            or not sql.unaliased:
            return False

        self.detected = False
        parsed = sql.parsed.copy()
        try:
            _, has_changed = self.do_check(parsed, db_id)
        except Exception as e:
            self.exception_case.append((sql, db_id, e))
            return False

        res = has_changed
        self.detect_update(sql, gold_sql, db_id, res, originalres)
        return res


# -------------------------------------------- convention: inconsistent cond ---
COMPARE_OPS = (
    sqlglot.expressions.EQ,
    # sqlglot.expressions.NEQ,
    sqlglot.expressions.GT,
    sqlglot.expressions.GTE,
    sqlglot.expressions.LT,
    sqlglot.expressions.LTE,
    # sqlglot.expressions.In,
    sqlglot.expressions.Like
)


def check_valid_condition(sql: SQL, expr: sqlglot.expressions.Expression) -> bool:
    assert isinstance(expr, COMPARE_OPS)
    assert sql.qualified
    _expr = expr.copy()
    left, right = _expr.left, _expr.right
    assert isinstance(left, sqlglot.expressions.Column) and isinstance(right, sqlglot.expressions.Literal)

    left.args['table'].replace(
        sqlglot.expressions.to_identifier(
            name=left.args['table'].args['table_name'],
            quoted=left.args['table'].args['quoted']
        )
    )
    table = left.args['table'].this

    query = f"SELECT 1 FROM `{table}` WHERE {_expr} LIMIT 1;"
    db = DBs[sql.db_id]
    result = db.execute_query(query=query, idx=sql.question_id)
    if result:
        return True
    return False


def _find_most_syntactically_similar_value(target_value: str, candidate_values: List[str]) -> List[Dict[str, float]]:
    """
    Finds the most syntactically similar value to the target value from the candidate values.

    Args:
        target_value (str): The target value to match.
        candidate_values (List[str]): The list of candidate values.
    """
    result = []
    for value in candidate_values:
        result.append({
                'value': value,
                'similarity': difflib.SequenceMatcher(None, value.lower(), target_value.lower()).ratio() if value else 0
            }
        )
    result = sorted(result, key=lambda x: x['similarity'], reverse=True)
    return result


class Inconsistent_Condition_Repairer(RepairerBase):
    def __init__(self, enable_vector_search: bool = True):
        super().__init__()
        self.enable_vector_search = enable_vector_search
        self.suspect: List[sqlglot.expressions.Expression] = []
        self.llm_prompt = Value_Specification_Prompt()

    def detect(self, sql: SQL, sql_gold: str, db_id: str, originalres: int) -> bool:
        if sql.parsed is None: return False
        if not sql.qualified: return False
        if not sql.unaliased: return False
        self.suspect = []
        db = DBs[db_id]
        for expr in sql.parsed.find_all(COMPARE_OPS):
            left = expr.left
            right = expr.right
            if isinstance(left, sqlglot.expressions.Column) and \
               isinstance(right, sqlglot.expressions.Literal):

                table = left.args['table'].args['table_name']
                column = left.args['this'].this
                column_info = db.get_column_info(table, column)

                if not right.args['is_string']:
                    continue

                # if date/time format was identified for this column, skip.
                # (support pre-seeds the keys with None; upstream only stores the
                # key when a format was actually recognised)
                if column_info.get('date_format') is not None or column_info.get('time_format') is not None:
                    continue

                if column_info['distinct_val']:
                    value = right.this
                    if value in column_info['distinct_val']:
                        pass
                    else:
                        self.suspect.append(expr)
                else:
                    try:
                        valid = check_valid_condition(sql, expr)
                    except FunctionTimedOut:
                        continue
                    except Exception:
                        continue

                    if not valid:
                        self.suspect.append(expr)

        detect = len(self.suspect) > 0
        self.detect_update(sql, sql_gold, db_id, detect, originalres)
        return detect

    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> Tuple[SQL, int]:
        assert sql.parsed and sql.qualified and sql.unaliased
        syntactically_similarity_threshold = 0.6
        db = DBs[sql.db_id]
        recommendations = []
        for expr in self.suspect:
            left = expr.left
            right = expr.right
            assert isinstance(left, sqlglot.expressions.Column) and \
                   isinstance(right, sqlglot.expressions.Literal)
            value = right.this
            table = left.args['table'].args['table_name']
            column = left.args['this'].this

            # search for "syntactically similar" value in current columns
            # search for "semantically similar" value in current columns
            syntactically_similar_vals_in_current_column = []
            semantically_similar_vals_in_current_column = []
            column_info = db.get_column_info(table, column)
            if column_info['distinct_val'] is not None:
                values_with_similarity = _find_most_syntactically_similar_value(value, list(column_info['distinct_val']))
                for value_similarity_info in values_with_similarity:
                    syntactically_similar_val, similarity = value_similarity_info['value'], value_similarity_info['similarity']
                    if similarity > syntactically_similarity_threshold:
                        syntactically_similar_vals_in_current_column.append(syntactically_similar_val)
                    if similarity == 1:
                        syntactically_similar_vals_in_current_column = [syntactically_similar_val]
                        break

                temp = []
                if self.enable_vector_search:
                    # Explicit verified provider supplies semantic value matches.
                    # Missing resources raise instead of suppressing this mechanism.
                    semantically_similar_vals_in_current_column = db.val_vec_query(table, column, value)
                    semantically_similar_vals_in_current_column = sorted(semantically_similar_vals_in_current_column, key=lambda x: x[1], reverse=True)
                    for semantically_similar_value, similarity in semantically_similar_vals_in_current_column:
                        if similarity >= 0.9:
                            temp.append(semantically_similar_value)
                        if similarity == 1:
                            temp = [semantically_similar_value]
                            break
                semantically_similar_vals_in_current_column = temp

            # search for "identical" value in all columns (except PK)
            identical_vals_in_all_columns = []
            for _table_name in db.schema.keys():
                for _column_name, column_info in db.schema[_table_name].items():
                    distinct_val = column_info['distinct_val']
                    if distinct_val is None:
                        continue
                    for val in distinct_val:
                        if value.lower() == val.lower():
                            identical_vals_in_all_columns.append({"table": _table_name, "column": _column_name, "value": val})

            # search for "identical" value in all Primary Keys
            identical_vals_in_pks = []
            sql_query_template = "SELECT 1 FROM `{table}` WHERE `{column}` = \"{value}\";"
            for _table, fks in db.pkfk['pk_dict'].items():
                for _column in fks:
                    try:
                        res = db.execute_query(
                            query=sql_query_template.format(table=_table, column=_column, value=value),
                            idx=sql.question_id
                        )
                    except BaseException as be:
                        raise be
                    if res:
                        identical_vals_in_pks.append({"table": _table, "column": _column, "value": value})

            recommendations = []
            syntactically_similar_vals_in_current_column = syntactically_similar_vals_in_current_column[:3] if len(syntactically_similar_vals_in_current_column) > 3 else syntactically_similar_vals_in_current_column
            for semantically_similar_val in semantically_similar_vals_in_current_column:
                recommendations.append(f"{table}.{column} does not contain the value '{value}'. But semantically similar value in {table}.{column} is '{semantically_similar_val}'.")
            for syntactically_similar_val in syntactically_similar_vals_in_current_column:
                recommendations.append(f"{table}.{column} does not contain the value '{value}'. But syntactically similar value in {table}.{column} is '{syntactically_similar_val}'.")
            for identical_val in (identical_vals_in_all_columns + identical_vals_in_pks):
                recommendations.append(f"{table}.{column} does not contain the value '{value}'. But '{identical_val['value']}' exists in {identical_val['table']}.{identical_val['column']}.")
            recommendations = '\n'.join(recommendations)

        # upstream quirk: set_params runs after the loop, so only the LAST suspect
        # contributes its (last-computed) recommendations — preserved.
        self.llm_prompt.set_params(expr, recommendations)
        prompt = self.llm_prompt.get_prompt()
        sql.repair_prompt.add(prompt)

        self.logging(sql.question_id, sql.statement, sql.statement, True, {})
        return sql, originalres


class LLM_Selection_Prompt:
    pass


# -------------------------------------------- convention: inconsistent join ---
sql_query_template = "SELECT 1 FROM `{T1}` JOIN `{T2}` ON `{T1}`.`{C1}` = `{T2}`.`{C2}` LIMIT 1"


class Inconsistent_Join_Repairer(RepairerBase):
    """
        target to Text-to-SQL error: **Inconsistent ON Condition**
    """
    def __init__(self, mode: str = 'relax'):
        super().__init__()
        self.mode = mode
        assert self.mode in ('restrict', 'relax')
        self.suspect = []
        self.llm_prompt = Inconsistent_Join_Prompt()

        self._cache: Set[Tuple[str, bool]] = set()

    def detect(self, sql: SQL, sql_gold: str, db_id: str, originalres: int) -> bool:
        if sql.parsed is None:
            return False
        if not sql.qualified:
            return False
        if not sql.unaliased:
            return False

        self.suspect = []
        db = DBs[sql.db_id]

        for join_expr in sql.parsed.find_all(sqlglot.expressions.Join):
            if not 'on' in join_expr.args:
                # JOIN with ON is likely a error
                continue

            on_expr = join_expr.args['on']

            if not isinstance(on_expr, sqlglot.expressions.EQ):
                if isinstance(on_expr, (sqlglot.expressions.Or, sqlglot.expressions.And)):
                    # ON cond1 AND/OR cond2 ...
                    continue
                else:
                    continue

            assert isinstance(on_expr, sqlglot.expressions.EQ)
            left, right = on_expr.left, on_expr.right
            if not isinstance(left, sqlglot.expressions.Column):
                continue
            if not isinstance(right, sqlglot.expressions.Column):
                continue

            assert isinstance(left, sqlglot.expressions.Column) and isinstance(right, sqlglot.expressions.Column)

            # unalias case should not happen here
            # calculation should never be on condition
            left_table, left_column = left.args['table'].args['reference_table_name'], left.args['this'].this
            right_table, right_column = right.args['table'].args['reference_table_name'], right.args['this'].this

            on_str = f"`{left_table}`.`{left_column}` = `{right_table}`.`{right_column}`".lower()
            if (on_str, True) in self._cache:
                self.suspect.append(on_expr)
            elif (on_str, False) in self._cache:
                pass
            else:
                # Restrict: check fk
                if self.mode == 'restrict':
                    if not db.column_exist_fk_relationship(left_table, left_column, right_table, right_column):
                        # inconsistent on condition here
                        ...

                # Relax: check whether result is empty
                elif self.mode == 'relax':
                    if db.column_exist_fk_relationship(left_table, left_column, right_table, right_column):
                        self._cache.add((on_str, False))
                        continue
                    sql_query = sql_query_template.format(T1=left_table, C1=left_column, T2=right_table, C2=right_column)
                    try:
                        res = db.execute_query(query=sql_query, idx=sql.question_id)
                        if res:
                            self._cache.add((on_str, False))
                        else:
                            self._cache.add((on_str, True))
                            self.suspect.append(on_expr)
                    except Exception:
                        ...
                else:
                    assert False and "mode in ('restrict', 'relax')"

        detect = len(self.suspect) != 0
        self.detect_update(sql, sql_gold, db_id, detect, originalres)
        return detect

    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> Tuple[SQL, int]:
        db = DBs[sql.db_id]
        for on_expr in self.suspect:
            left, right = on_expr.left, on_expr.right
            assert isinstance(left, sqlglot.expressions.Column) and isinstance(right, sqlglot.expressions.Column)
            left_table, left_column = left.args['table'].args['reference_table_name'], left.args['this'].this
            right_table, right_column = right.args['table'].args['reference_table_name'], right.args['this'].this
            self.llm_prompt.set_params(left_table, left_column, right_table, right_column, on_expr)
            prompt = self.llm_prompt.get_prompt()
            sql.repair_prompt.add(prompt)

        self.logging(sql.question_id, sql.statement, sql.statement, True, {})
        return sql, originalres


# ---------------------------------------------- convention: inconsistent IN ---
class Inconsistent_IN_Repairer(RepairerBase):
    """
        target to Text-to-SQL error: **Inconsistent IN**
    """
    def __init__(self, mode: str = 'relax'):
        super().__init__()
        assert mode in ('relax', 'restrict')
        self.mode = mode
        self.suspect: List[sqlglot.expressions.In] = []
        self.llm_prompt = Inconsistent_IN_Prompt()
        self.inconsistent_join_pairs: Tuple[Tuple[str, str], Tuple[str, str]] = []  # ((left_table, left_col), (right_table, right_col))

        self._cache: Set[Tuple[str, bool]] = set()

    def detect(self, sql: SQL, sql_gold: str, db_id: str, originalres: int) -> bool:
        if sql.parsed is None: return False
        if not sql.qualified: return False
        if not sql.unaliased: return False

        self.suspect: List[sqlglot.expressions.In] = []

        if sql.executable == False:
            return False

        db = DBs[sql.db_id]

        root = sql.scope_root

        for scope in root.traverse():
            if not scope.is_subquery:
                continue
            if isinstance(scope.expression, (sqlglot.expressions.Intersect, sqlglot.expressions.Union, sqlglot.expressions.Except)):
                subquery = scope.expression.left
                assert isinstance(subquery, sqlglot.expressions.Select)
            else:
                assert isinstance(scope.expression, sqlglot.expressions.Select)
                if not isinstance(scope.expression.parent, sqlglot.expressions.Subquery):
                    continue
                assert isinstance(scope.expression.parent, sqlglot.expressions.Subquery)
                subquery = scope.expression

            in_exp = subquery.parent.parent
            if isinstance(in_exp, sqlglot.expressions.Subquery):
                in_exp = in_exp.parent
            if not isinstance(in_exp, sqlglot.expressions.In):
                continue

            assert len(subquery.expressions) == 1

            in_right_col_exp = subquery.expressions[0]
            AggFuncType = (sqlglot.expressions.Max, sqlglot.expressions.Min, sqlglot.expressions.Sum, sqlglot.expressions.Avg)
            if isinstance(in_right_col_exp, AggFuncType):
                in_right_col_exp = in_right_col_exp.args['this']
            if isinstance(in_right_col_exp, sqlglot.expressions.Alias):
                in_right_col_exp = in_right_col_exp.this
            assert isinstance(in_right_col_exp, sqlglot.expressions.Column)
            in_right_col_name = in_right_col_exp.args['this'].this
            in_right_col_table_name = in_right_col_exp.args['table'].args['table_name']

            in_left_col_exp = in_exp.args['this']
            in_left_col_name = in_left_col_exp.args['this'].this
            in_left_col_table_name = in_left_col_exp.args['table'].args['table_name']

            if in_left_col_table_name.lower() == in_right_col_table_name.lower() and in_left_col_name.lower() == in_right_col_name.lower():
                continue

            in_str = f"`{in_left_col_table_name}`.`{in_left_col_name}` = `{in_right_col_table_name}`.`{in_right_col_name}`".lower()

            if (in_str, True) in self._cache:
                # upstream appends the *string* here (not the expression); repair
                # filters non-In entries, so behaviour is identical — preserved.
                self.suspect.append(in_str)
            elif (in_str, False) in self._cache:
                pass
            else:
                if self.mode == 'restrict':
                    # here we have in_left_col and in_right_col! check FK relationship.
                    if db.column_exist_fk_relationship(in_left_col_table_name, in_left_col_name, in_right_col_table_name, in_right_col_name):
                        self._cache.add((in_str, False))
                        continue
                    else:
                        self._cache.add((in_str, True))
                        self.suspect.append(in_exp)

                elif self.mode == 'relax':
                    if db.column_exist_fk_relationship(in_left_col_table_name, in_left_col_name, in_right_col_table_name, in_right_col_name):
                        self._cache.add((in_str, False))
                        continue

                    sql_query = sql_query_template.format(
                        T1=in_left_col_table_name,
                        C1=in_left_col_name,
                        T2=in_right_col_table_name,
                        C2=in_right_col_name
                    )
                    try:
                        res = db.execute_query(query=sql_query, idx=sql.question_id)
                        if res:
                            self._cache.add((in_str, False))
                        else:
                            self._cache.add((in_str, True))
                            self.suspect.append(in_exp)
                    except Exception:
                        ...

        detected = len(self.suspect) > 0
        self.detect_update(sql, sql_gold, db_id, detected, originalres)
        return detected

    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> Tuple[SQL, int]:
        for in_exp in self.suspect:
            if not isinstance(in_exp, sqlglot.expressions.In):
                continue

            assert len(in_exp.args['query'].this.expressions) == 1

            in_right_col_exp = in_exp.args['query'].this.expressions[0]
            AggFuncType = (sqlglot.expressions.Max, sqlglot.expressions.Min, sqlglot.expressions.Sum, sqlglot.expressions.Avg)
            if isinstance(in_right_col_exp, AggFuncType):
                in_right_col_exp = in_right_col_exp.args['this']
            if isinstance(in_right_col_exp, sqlglot.expressions.Alias):
                in_right_col_exp = in_right_col_exp.this
            assert isinstance(in_right_col_exp, sqlglot.expressions.Column)
            in_right_col_name = in_right_col_exp.args['this'].this
            in_right_col_table_name = in_right_col_exp.args['table'].args['table_name']

            in_left_col_exp = in_exp.args['this']
            assert isinstance(in_left_col_exp, sqlglot.expressions.Column)
            in_left_col_name = in_left_col_exp.args['this'].this
            in_left_col_table_name = in_left_col_exp.args['table'].args['table_name']

            self.llm_prompt.set_params(in_left_col_table_name, in_left_col_name, in_right_col_table_name, in_right_col_name, in_exp)
            prompt = self.llm_prompt.get_prompt()
            sql.repair_prompt.add(prompt)

        self.logging(sql.question_id, sql.statement, sql.statement, True, {})
        return sql, originalres


# ------------------------------------------ convention: comparison misuse ---
ComparisonAggFuncSet = (
    sqlglot.expressions.Max,
    sqlglot.expressions.Min,
)

ComparisonOpsSet = (
    sqlglot.expressions.LT,
    sqlglot.expressions.LTE,
    sqlglot.expressions.GT,
    sqlglot.expressions.GTE
)


class Comparison_Repairer(RepairerBase):
    """
        target to Text-to-SQL error: **Comparison Misuse**
    """
    def __init__(self):
        super().__init__()
        self.suspect = []
        self.llm_prompt = Comparison_Misuse_Prompt()

    def detect(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> bool:
        if sql.parsed is None:
            return False
        if not sql.qualified:
            return False
        if not sql.unaliased:
            return False

        self.suspect = []
        db = DBs[sql.db_id]

        for comparsion_op in ComparisonOpsSet:
            for compare_expr in sql.parsed.find_all(comparsion_op):
                left, right = compare_expr.left, compare_expr.right
                if not isinstance(left, sqlglot.expressions.Column):
                    continue
                if not isinstance(right, sqlglot.expressions.Literal):
                    continue
                assert isinstance(left, sqlglot.expressions.Column)
                assert isinstance(right, sqlglot.expressions.Literal)
                column_name = left.args['this'].this
                table_name = left.args['table'].args['table_name']
                if not db.is_orderable(table_name, column_name):
                    self.suspect.append(compare_expr)

        for comparsion_func in ComparisonAggFuncSet:
            for func_expr in sql.parsed.find_all(comparsion_func):
                if func_expr.args['this'].key == 'column':
                    column_name = func_expr.args['this'].args['this'].this
                    table_name = func_expr.args['this'].args['table'].args['table_name']
                    if not db.is_orderable(table_name, column_name):
                        self.suspect.append(func_expr)

        detect: bool = len(self.suspect) != 0

        self.detect_update(sql, gold_sql, db_id, detect, originalres)
        return detect

    def repair(self, sql: SQL, gold_sql: str, db_id: str, originalres: int) -> Tuple[SQL, int]:
        for compare_expr in self.suspect:
            if isinstance(compare_expr, ComparisonOpsSet):
                left, right = compare_expr.left, compare_expr.right
                assert isinstance(left, sqlglot.expressions.Column)
                assert isinstance(right, sqlglot.expressions.Literal)
                column_name = left.args['this'].this
                table_name = left.args['table'].args['table_name']
            elif isinstance(compare_expr, ComparisonAggFuncSet):
                assert compare_expr.args['this'].key == 'column'
                column_name = compare_expr.args['this'].args['this'].this
                table_name = compare_expr.args['this'].args['table'].args['table_name']
            else:
                ...
            self.llm_prompt.set_params(table_name, column_name, compare_expr)
            prompt = self.llm_prompt.get_prompt()
            sql.repair_prompt.add(prompt)

        self.logging(sql.question_id, sql.statement, sql.statement, True, {})
        return sql, originalres
