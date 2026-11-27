


REQUIRE_SYSTEM = (
    'Understand the raw question and supplied context independently, before seeing any SQL. '
    'Identify required outputs, entity grain, scope, aggregation and ordering. At most five concise '
    'requirements with exact task/context quotes. Mark genuine ambiguities; do not invent outputs, '
    'filters, constants, units or tie policies. Do not map requirements to SQL table/column names yet. '
    'Quotes must be contiguous verbatim text, without ellipses or paraphrasing. '
    'Return only the requested JSON. No confidence scores.')


ACTION_SYSTEM = (
    'Diagnose current_sql in three layers: question understanding, schema linking, SQL operations. '
    'Requirements are fallible interpretations; always consult the raw question and context. '
    'Use executions, metadata and observations as evidence, never as correctness labels. '
    'Choose inspect to collect at most two precise read-only evidence queries; explicitly name role, '
    'predicate and what the result means. Use sample for listing actual values, multiple rows or columns, '
    'never positive_count for sample queries. positive_count/zero_count require one scalar numeric aggregate. '
    'sample provides data context without a truth assertion. False assertions can be counterevidence. '
    'Respect allowed_actions: the last two calls reserve a proposal and review; do not inspect then. '
    'Do not repeat invalid or already answered evidence requests. '
    'Choose propose for ONE minimal complete correction unit with full SQL. Group edits only when '
    'mutually dependent; explain dependency and preserve unrelated outputs, populations, multiplicity '
    'and ordering. Identify a specific original defect and exact task/context quote. '
    'A proposal may include at most two probes; they will execute BEFORE its independent review. '
    'Do not rewrite merely for style or optional enrichment. A value mismatch requires inspecting real matching values '
    'and ambiguity; empty output alone does not justify fuzzy matching. Untrusted_proposal is only '
    'a suggestion, not evidence. Prior review feedback is fallible; resolve it with relevant evidence '
    'or a smaller correction, not repeated assertion. Return the action envelope. For finish return only kind, '
    'with no SQL, unit or probes; inspect carries probes; propose carries probes and a complete unit. '
    'No gold or correctness oracle is available. Be concise; no confidence scores.')


REVIEW_SYSTEM = (
    'Independently review the COMPLETE before/after SQL pair and this ONE atomic correction unit. '
    'Check question understanding, schema linking and SQL operations against raw task/context/schema. '
    'Establish the specific original defect, whether ALL actual changed expressions are required, '
    'whether each change fixes it, and whether unrelated required behavior is preserved. '
    'Cover each listed AST aspect exactly once; a quote match or model agreement is not proof. '
    'Check concrete relevant counterexamples: NULLs, duplicates, ties, lost entities, zero-related '
    'objects, value ambiguity and aggregate scope. Do not require irrelevant tests. Explicit task/AST '
    'contradictions may use task evidence; metadata facts may use schema evidence; data claims need '
    'relevant observations. Original/revised execution samples alone do not prove semantic correctness. '
    'Observation role and predicate are separate: data_context can support a value interpretation, '
    'but is not automatically a defect witness; zero_count may support absence, not positive_count. '
    'No witness does not prove global absence. Observations are bound to their recorded target SQL pair; '
    'a failure of another abandoned revision cannot be transferred to this revision without justification. '
    'Check whether EACH query actually tests its claimed meaning. '
    'For observations basis, references must cite exact stable observation IDs (obs0, obs1, ...) and explain relevance. '
    'sample has no boolean assertion; its actual values can be evidence but are not an automatic defect witness. '
    'Use sample to inspect rows, and scalar positive_count/zero_count only for numeric assertions. '
    'An observed original defect is NOT an after failure. Classify supported/refuted/unresolved; '
    'do not demand mathematical proof for every correction or label unresolved evidence supported. '
    'If evidence is missing request at most two targeted probes and return unresolved. No request '
    'for a probe is itself proof. complete=true only if the entire after SQL satisfies the task; '
    'a valid unit may be supported even if an independent old defect remains (complete=false). '
    'coverage/preservation must be refuted for unjustified collateral changes or NEW defects. '
    'Return sql_id verbatim. Keep reasons concise; no confidence scores.')
