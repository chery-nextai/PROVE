from sqlglot import exp
import sqlglot
from prove.database import query


def change_facts(before, after, dialect):
    def facts(sql):
        tree = query(sql, dialect)
        render = lambda nodes: [n.sql(dialect=dialect, normalize=True) for n in nodes]
        return dict(output=render(tree.selects),
            relations=render(tree.find_all(exp.Table, exp.Join)),
            grain=render(tree.find_all(exp.Group, exp.Distinct)),
            aggregation=render(tree.find_all(exp.AggFunc)),
            filters=render(tree.find_all(exp.Where, exp.Having)),
            ordering=render(tree.find_all(exp.Order, exp.Limit, exp.Offset)),
            composition=render(tree.find_all(exp.SetOperation, exp.CTE)))
    try:
        a, b = facts(before), facts(after)
        return {key: dict(before=a[key], after=b[key]) for key in a if a[key] != b[key]}
    except (ValueError, sqlglot.errors.SqlglotError):
        return {'unparsed': dict(before=before, after=after)}
