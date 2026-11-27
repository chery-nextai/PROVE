from decimal import Decimal
from sqlglot import exp
import json
import sqlglot
from prove.database import public_result, query


def anchored(quote, question, context=None):
    normalize = lambda value: ' '.join(value.casefold().split())
    if not quote.strip():
        return False
    return any(normalize(quote) in normalize(text) for text in [question, *(context or {}).values()])


def probe_shape(sql, dialect='sqlite'):
    """Conservative shape facts, not semantic assertions or SQL rewrites."""
    try:
        ast = sqlglot.parse_one(sql, read=dialect)
        # Aggregation inside a subquery/window does not collapse outer rows.
        aggregate = any(isinstance(node, exp.AggFunc)
                        for expression in getattr(ast, 'expressions', [])
                        for node in expression.walk(prune=lambda n: isinstance(n, (exp.Subquery, exp.Window))))
        scalar = isinstance(ast, exp.Select) and not ast.args.get('group') and aggregate
        numeric_shape = bool(scalar and len(ast.expressions) == 1)
        return scalar, numeric_shape
    except sqlglot.errors.SqlglotError:
        return False, False


def probe_issue(sql, expectation, dialect='sqlite'):
    scalar, numeric_shape = probe_shape(sql, dialect)
    if expectation == 'rows_exist' and scalar:
        return 'aggregate_is_not_row_witness'
    if expectation != 'rows_exist' and not numeric_shape:
        return 'count_assertion_requires_scalar_aggregate'
    return None


def observe(db, probe, target=None, observation_id=None):
    """Record a typed observation, without automatically interpreting intent."""
    issue = None if probe.predicate == 'sample' else probe_issue(probe.sql, probe.predicate, db.dialect)
    result = {'status': 'unavailable', 'reason': issue} if issue else db.execute(probe.sql)
    value = None
    if result['status'] == 'ok':
        rows = result['rows']
        if probe.predicate == 'rows_exist':
            value = bool(rows)
        elif probe.predicate != 'sample' and (len(rows) == 1 and len(rows[0]) == 1
              and isinstance(rows[0][0], (int, float, Decimal)) and not isinstance(rows[0][0], bool)):
            value = rows[0][0] > 0 if probe.predicate == 'positive_count' else rows[0][0] == 0
    return dict(id=observation_id, **probe.model_dump(), target=target, predicate_observed=value, execution=public_result(result))


def fact_identity(observations, dialect='sqlite'):
    """Rewording a claim or re-running a cached query is not a new fact."""
    return frozenset(json.dumps(dict(sql=query(o['sql'], dialect).sql(dialect=dialect, normalize=True), execution={k: v for k, v in o['execution'].items()
                        if k != 'seconds'}), sort_keys=True, ensure_ascii=False)
                     for o in observations if o['execution']['status'] == 'ok')
