import hashlib
import json
from prove.contracts import review_contract
from prove.database import public_result
from prove.dialect import dialect_system
from prove.models import structured
from prove.prompts import REVIEW_SYSTEM
from prove.sql import change_facts


def delta_facts(before, after, db):
    changes = change_facts(before, after, db.dialect)
    if 'unparsed' in changes or not changes:
        return changes
    a, b = db.execute(before), db.execute(after)
    if a['status'] == b['status'] == 'ok' and a.get('columns') != b.get('columns'):
        # SELECT * can change its expansion even when the projection AST is unchanged.
        changes.setdefault('output', {}).update(before_columns=a.get('columns'), after_columns=b.get('columns'))
    return changes


def review_unit(state, before, unit, requirements, observations, client, arm='full'):
    changes = delta_facts(before, unit.sql, state.schema.db)
    if not changes or 'unparsed' in changes:
        return None, 'unparsed_or_no_change'
    identity = hashlib.sha256((before+'\0'+unit.sql).encode()).hexdigest()[:16]
    per_change = arm != 'without_per_change_check'
    adaptive = arm != 'without_adaptive_probes'
    contract = review_contract(changes, observations, identity, per_change, adaptive)
    packet = dict(question=state.question, context=state.context, schema=state.schema.describe(),
        requirements=requirements, sql_id=identity, before=before, after=unit.sql, unit=unit.model_dump(),
        changes=changes, observations=observations,
        executions={name: public_result(state.schema.db.execute(sql))
                    for name, sql in [('before', before), ('after', unit.sql)]})
    if state.schema.dialect != 'sqlite':
        packet['dialect'] = state.schema.dialect
    system = REVIEW_SYSTEM
    if not per_change:
        packet.pop('changes')
        system = system.replace('Cover each listed AST aspect exactly once; a quote match or model agreement is not proof. ',
                                'Review the full before/after SQL overall; a quote match or model agreement is not proof. ')
    if not adaptive:
        system = system.replace('If evidence is missing request at most two targeted probes and return unresolved. ',
                                'No additional probes are available; if evidence is insufficient return unresolved. ')
    verdict = structured(client, json.dumps(packet, ensure_ascii=False), dialect_system(system, state), contract)
    checks = verdict.checks if per_change else []
    aspects = [c.aspect for c in checks]
    if per_change and (len(aspects) != len(set(aspects)) or set(aspects) != set(changes)):
        return verdict, 'incomplete_delta_coverage'
    by_id = {o['id']: o for o in observations}
    if not per_change:
        for ref in verdict.evidence_references:
            observation = by_id.get(ref)
            if (not observation or observation['execution']['status'] != 'ok' or
                    (observation['predicate'] != 'sample' and observation['predicate_observed'] is None)):
                return verdict, 'unavailable_evidence_reference'
    for c in checks:
        if c.basis == 'observations' and (not c.references or any(
                ref not in by_id or by_id[ref]['execution']['status'] != 'ok'
                or (by_id[ref]['predicate'] != 'sample' and by_id[ref]['predicate_observed'] is None)
                for ref in c.references)):
            return verdict, 'unavailable_evidence_reference'
    if arm == 'without_semantic_acceptance':
        # All programmatic checks above remain binding. Do not certify this SQL.
        verdict.complete = False
        return verdict, 'supported'
    values = [verdict.original_defect, verdict.coverage, verdict.preservation, *(c.verdict for c in checks)]
    if 'refuted' in values:
        return verdict, 'refuted'
    if 'unresolved' in values or verdict.probes:
        return verdict, 'unresolved'
    return verdict, 'supported'
