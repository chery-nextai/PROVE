"""MapleRepair prompt templates, ported verbatim from NL2SQL_Error_Empirical/MapleRepair.

const.py supplies the pipeline-level scaffolding (base/cot/error/result/hint);
repairer_prompt.py supplies the per-rule-component hint blocks that rule repairers
append to ``SQL.repair_prompt``. Template text is unchanged; only the parameters
that used to come from the original dataset JSON ([Database info]/[Foreign keys])
are fed from this repo's frozen schema facts.
"""

BASE_PROMPT = """
[Objective]
Your objective is to make sure a query follows the database admin instructions and use the correct conditions.
Please use valid SQLite syntax. All SQL must be in the markdown code block and indicate script type in the code block.
[Instruciton]
- When you need to find the highest or lowest values based on a certain condition, using ORDER BY + LIMIT 1 is prefered over using MAX/MIN within sub queries.
- Do not select extra columns that are not explicitly requested in the query.
- In sql, just select columns that are explicitly requested in the query.
- Make sure you only output the information that is asked in the question. If the question asks for a specific column, make sure to only include that column in the SELECT clause, nothing more.
- Predicted query should return all of the information asked in the question without any missing or extra information.
- No matter of how many things the question asks, you should only return one SQL query as the answer having all the information asked in the question, seperated by a comma.
- Using || ' ' ||  to concatenate is string is banned and using that is punishable by death. Never concatenate columns in the SELECT clause.
- If you are joining multiple tables, make sure to use alias names for the tables and use the alias names to reference the columns in the query. Use T1, T2, T3, ... as alias names.
- If you are doing a logical operation on a column, such as mathematical operations and sorting, make sure to filter null values within those columns.
- After all above instructions are done. You should read [Hint] carefully if [Hint] exists and follow the instructions in [Hint] to repair the query. Please be aware that [Hint] may not contain all errors in the query! You should check the query carefully and fix all errors.
[Query]
{query}
[Evidence]
{evidence}
[Database info]
{desc_str}
[Foreign keys]
{fk_str}
[old SQL]
```sql
{sql_statement}
```
"""

COT_PROMPT = """
Take a deep breath and think step by step to find the correct sqlite SQL query. If you follow all the instructions and generate the correct query, I will give you 1 million dollars.
"""

SQL_ERR_PROMPT = """
[Error message]
{err_msg}
"""

SQL_RESULT_PROMPT = """
[Query result]
{query_result}
"""

HINT = """
[Hint]
{hint_msg}
"""


class Subquery_MINMAX_Prompt:
    prompt = "It seems that you use MAX/MIN within sub queries to find the highest or lowest values based on a certain condition. Please use ORDER BY + LIMIT 1 when you need to find the highest or lowest values based on a certain condition instead of using MAX/MIN within sub queries.\n"

    def __init__(self):
        pass

    def set_params(self, suspect):
        pass

    def get_prompt(self, ) -> str:
        return self.prompt


class Output_Format_Hallucination_Prompt:
    prompt = "This SQL query use `|| ' ' ||` to concatenate columns in the SELECT clause which is banned and using that is punishable by death. You should never use `|| ' ' ||` to concatenate columns in the SELECT clause. Please rewrite the SELECT clause without concatenating columns with `|| ' ' ||`!\n"

    def __init__(self):
        pass

    def set_params(self, T1_name, C1, T2_name, C2, on_expr):
        pass

    def get_prompt(self) -> str:
        return self.prompt


class Value_Specification_Prompt:
    error_desc = "Value Specification Error is that the value you selected in the SQL query does not exist in the specified column. This discrepancy can be attributed to four primary reasons: 1. The value you chose may be semantically similar to the values in the column but not an exact match. For instance, the column might contain 'Apple' while you searched for 'apple' (case sensitivity). 2. The value you are looking for might actually reside in a different column. Ensure that you are querying the correct column that contains the expected value. 3. The value itself is completely wrong. 4. The question itself asks you to use this value, which is typically enclosed in quotation marks."
    general_repair_instr = "For reason 1, you should consider using the similar value in the column. For reason 2, you should consider using the column that contains the identical value. For reason 3, you should use correct value according to the question and evidence. For reason 4, you should check the question again and make sure that the question itself asks you to use this value even if it is not existed in database."
    error_symptom = "The `{conditions}` in your SQL query is Value Specification Error."
    specific_repair_instr = "Based on the values you choose, we recommend you the syntactically similar value in the column, the semantically similar value in the column and the columns that identical value appears in. \n{recommendations}\n\nThere recommendation may or may not be correct for this question. You should reformulate the condition using the recommendation or reformulate it completely based on the question and evidence."
    specific_repair_instr_without_recommendations = "There is no similar value in the column and no identical value appears in other columns. You should check whether you completely get the value wrong (reason 3) or the question itself asks you to use this value (reason 4)."

    def __init__(self):
        pass

    def set_params(self, conditions, recommendations: str, attempts=None):
        self.conditions = conditions
        self.recommendations = recommendations
        self.attempts = attempts

    def get_prompt(self, enable_attempt: bool = False) -> str:
        if enable_attempt:
            if self.recommendations:
                prompt = '\n\n'.join([self.error_desc, self.general_repair_instr, self.error_symptom.format(conditions=self.conditions), self.specific_repair_instr.format(recommendations=self.recommendations)])
            else:
                prompt = '\n\n'.join([self.error_desc, self.general_repair_instr, self.error_symptom.format(conditions=self.conditions), self.specific_repair_instr_without_recommendations])
        else:
            if self.recommendations:
                prompt = '\n\n'.join([self.error_desc, self.general_repair_instr, self.error_symptom.format(conditions=self.conditions), self.specific_repair_instr.format(recommendations=self.recommendations)])
            else:
                prompt = '\n\n'.join([self.error_desc, self.general_repair_instr, self.error_symptom.format(conditions=self.conditions), self.specific_repair_instr_without_recommendations])
        return prompt


class Inconsistent_Join_Prompt:
    error_desc = "Inconsistent ON Condition Error is that the ON condition of a JOIN operation is inconsistent and JOIN with such Inconsistent ON condition will not return any reasonable result."
    general_repair_instr = "Under normal circumstances, the ON condition of a JOIN operation should have some relationship between the two tables and Foreign Key constraints are most common relationships. Please check the relationship between the two tables and make sure the ON condition has relationship and is correct. If there is no relationship between the two tables, you may need to join more tables to get the correct relationship between two tables."
    error_symptom = "In this SQL query, `{T1}.{C1}` is irrelavant to `{T2}.{C2}`. So the ON condition of a JOIN operation `{on_expr}` is inconsistent and may not be correct."
    specific_repair_instr = "You should choose the correct columns from tables {T1} and {T2} to form the correct ON condition. If there is no relationship between tables {T1} and {T2}, you may need to join more tables to get the correct relationship between  {T1} and {T2}."

    def __init__(self):
        pass

    def set_params(self, T1_name: str, C1: str, T2_name: str, C2: str, on_expr):
        self.T1_name = T1_name
        self.C1 = C1
        self.T2_name = T2_name
        self.C2 = C2
        self.on_expr = on_expr.sql(dialect=_DIALECT)

    def get_prompt(self) -> str:
        prompt = '\n\n'.join([self.error_desc, self.general_repair_instr, self.error_symptom.format(T1=self.T1_name, C1=self.C1, T2=self.T2_name, C2=self.C2, on_expr=self.on_expr), self.specific_repair_instr.format(T1=self.T1_name, C1=self.C1, T2=self.T2_name, C2=self.C2)])
        return prompt


class Inconsistent_IN_Prompt:
    error_desc = "Inconsistent IN Error is that the two columns between IN operator are unrelated. Two unrelated columns between IN operator will cause the query to return an empty result."
    general_repair_instr = "Two columns between IN operator should be related. Please consider use related columns between IN operator."
    error_symptom = "In this SQL query, two columns `{T1_name}.{C1}` and `{T2_name}.{C2}` between `{in_expr}` are unrelated. We consider this is an Inconsistent IN error."
    specific_repair_instr = "Two columns `{T1_name}.{C1}` and `{T2_name}.{C2}` between `{in_expr}` are unrelated. Please consider use related columns between IN operator."

    def __init__(self):
        pass

    def set_params(self, T1: str, C1: str, T2: str, C2: str, in_expr) -> None:
        self.T1 = T1
        self.T2 = T2
        self.C1 = C1
        self.C2 = C2
        self.in_expr = in_expr

    def get_prompt(self) -> str:
        prompt = '\n\n'.join([
            self.error_desc,
            self.general_repair_instr,
            self.error_symptom.format(T1_name=self.T1, T2_name=self.T2, C1=self.C1, C2=self.C2, in_expr=self.in_expr.sql(dialect=_DIALECT)),
            self.specific_repair_instr.format(T1_name=self.T1, T2_name=self.T2, C1=self.C1, C2=self.C2, in_expr=self.in_expr.sql(dialect=_DIALECT))
        ])
        return prompt


class Comparison_Misuse_Prompt:
    error_desc = "Comparison Misuse Error is that the column used in comparison (<=> operator, MIN/MAX) is not orderable. Numeric types (INT, REAL, ...) are orderable obviously, but some column in TEXT types are also orderable."
    general_repair_instr = "Orderable columns should be used in comparison operators. Please check the columns used in comparison operators and replace those are not orderable. Then rewrite the rest part of sql query if it is needed based on the question and evidence."
    error_symptom = "In this SQL query, `{table}.{col}` in `{compare_expr}` is not orderable. It is considered as a comparison misuse error."
    specific_repair_instr = "Please replace `{table}.{col}` in `{compare_expr}` with a orderable column and rewrite the rest part of sql query if it is needed based on the question and evidence."

    def __init__(self):
        pass

    def set_params(self, table: str, column: str, compare_expr) -> None:
        self.table = table
        self.column = column
        self.compare_expr = compare_expr.sql("sqlite")

    def get_prompt(self) -> str:
        prompt = '\n\n'.join([self.error_desc, self.general_repair_instr, self.error_symptom.format(table=self.table, col=self.column, compare_expr=self.compare_expr), self.specific_repair_instr.format(table=self.table, col=self.column, compare_expr=self.compare_expr)])
        return prompt


class ON_TableColumn_Mismatch_Prompt:
    prompt = """
The SQL query contains a specific syntax error due to the column `{c1}` does not exist in table `{t1}` for the `{t1}.{c1}` in the ON condition of the JOIN operation `{join_str}`. The reason you select column `{c1}` for table `{t1}` mistakenly is probably that you want to join table `{t1}` and `{t2}`. 

Please check whether you really want to join table `{t1}` and `{t2}` based on the question, evidence and database infomation. If so, the following two scenarios and their solutions may help you.

Incorrect Column Selection:
- Scenario: There is a column in `{t1}` and `{t2}` that can be used for joining (e.g., a foreign key), but the wrong column `{c1}` was chosen from `{t1}`.
- Solution: Identify the correct column in `{t1}` that can be used for joining with `{t2}` and update the ON condition accordingly.

No Direct Joining Column:
- Scenario: There is no direct joining column between `{t1}` and `{t2}`.
- Solution: Consider joining through an intermediary table that has relationships with both `{t1}` and `{t2}`. This may involve adding an additional JOIN clause to establish the connection.

It is also possible that you find `{t1}` or `{t2}` is not the correct table to answer the question. If so, the following scenario and its solution may help you.

Incorrect Table Selection:
- Scenario: Either `{t1}` or `{t2}` is not the correct table to answer the question.
- Solution: Review the query's requirements and select the appropriate tables. Rewrite the SQL query to ensure it uses the correct tables and columns.

Please resolve this syntax error and check the SQL query again to make sure it can answer the question correctly!
"""

    def __init__(self):
        self.target_scope = None

    def set_params(self, join_expr, col, table, target_scope):
        self.target_scope = target_scope
        self.join_expr_str = join_expr.sql(dialect=_DIALECT)

        self.c1: str = col
        self.t1: str = target_scope.sources[table].name

        on_expr = join_expr.args['on']
        left = on_expr.left
        right = on_expr.right

        left_table = left.table     # alias_or_name
        right_table = right.table   # alias_or_name

        left_table = target_scope.sources[left_table].name
        right_table = target_scope.sources[right_table].name

        if left_table.lower() != self.t1.lower():
            self.t2 = left_table
        else:
            self.t2 = right_table

    def get_prompt(self) -> str:
        prompt = self.prompt.format(
            t1=self.t1,
            c1=self.c1,
            t2=self.t2,
            join_str=self.join_expr_str
        )
        return prompt


class Empty_Result_Prompt:
    prompt = """
The return of SQL query should not be empty! You should check the SQL query again to make sure that this SQL query answer the question correctly!
"""

    def __init__(self):
        pass

    def get_prompt(self) -> str:
        return self.prompt


class Only_Single_NULL_Prompt:
    prompt = """
The return of SQL query should not be a single NULL value! You should check the SQL query again to make sure that this SQL query answer the question correctly!
"""

    def __init__(self):
        pass

    def get_prompt(self) -> str:
        return self.prompt


class Order_Select_Prompt:
    prompt = """
- Do not select extra columns that are not explicitly requested in the query.
- In sql, just select columns that are explicitly requested in the query.
"""

    def __init__(self):
        pass

    def get_prompt(self) -> str:
        return self.prompt


# Late-bound to avoid a circular import with the support module (which owns the dialect).
def _bind_dialect(dialect):
    global _DIALECT
    _DIALECT = dialect


_DIALECT = 'sqlite'
