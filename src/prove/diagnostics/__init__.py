from prove.diagnostics.empty import gate_empty, is_effectively_empty
from prove.diagnostics.execution import gate_execute
from prove.diagnostics.probes import _literal_membership_evidence, _join_inflation_evidence
from prove.diagnostics.quality import gate_quality


def findings(state, sql, execution, trace):
    """Cheap observations/suggestions never mutate the candidate or checkpoint."""
    messages = []
    gate, suggested = gate_execute(state, sql)
    state.diagnosis.gates.append(gate)
    trace.append(dict(stage='probe', gate_index=len(state.diagnosis.gates)-1))
    messages.append(gate.finding)
    if suggested and suggested != sql:
        messages.append('Unverified deterministic suggestion: '+suggested)
    if execution['status'] == 'ok' and state.schema.db.max_calls-state.schema.db.calls >= 8:
        if is_effectively_empty(execution['rows'], sql):
            gate, suggestion = gate_empty(state, sql)
            state.diagnosis.gates.append(gate)
            trace.append(dict(stage='probe', gate_index=len(state.diagnosis.gates)-1))
            messages += [p.finding for p in gate.probes if p.finding]
            if suggestion and suggestion != sql:
                messages.append('Unverified value suggestion: '+suggestion)
        else:
            gate, _ = gate_quality(state, sql, execution['rows'])
            state.diagnosis.gates.append(gate)
            trace.append(dict(stage='probe', gate_index=len(state.diagnosis.gates)-1))
            if gate.status != 'PASS':
                messages.append(gate.finding)
        messages += [_literal_membership_evidence(state, sql), _join_inflation_evidence(state, sql)]
    return '\n'.join(m for m in messages if m)
