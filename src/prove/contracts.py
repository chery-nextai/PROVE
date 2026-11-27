from pydantic import BaseModel, ConfigDict, Field, create_model, model_validator
from typing import Literal
from prove.database import query


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Requirement(Contract):
    quote: str = Field(min_length=1, max_length=160)
    meaning: str = Field(min_length=1, max_length=200)
    aspect: Literal['output', 'grain', 'filter', 'aggregation', 'ordering', 'coverage', 'relation']
    ambiguous: bool = False


Judgment = Literal['supported', 'refuted', 'unresolved']


class Requirements(Contract):
    requirements: list[Requirement] = Field(min_length=1, max_length=5)


class Probe(Contract):
    sql: str = Field(min_length=1)
    role: Literal['original_defect', 'revision_failure', 'data_context']
    predicate: Literal['sample', 'rows_exist', 'positive_count', 'zero_count']
    meaning: str = Field(min_length=1, max_length=180)


class Unit(Contract):
    sql: str = Field(min_length=1)
    requirement_quote: str = Field(min_length=1, max_length=160)
    original_defect: str = Field(min_length=1, max_length=180)
    dependency: str = Field(min_length=1, max_length=180)
    preserve: list[str] = Field(min_length=1, max_length=4)


class Action(Contract):
    kind: Literal['inspect', 'propose', 'finish']
    probes: list[Probe] = Field(max_length=2)
    unit: Unit | None

    @model_validator(mode='after')
    def matching_payload(self):
        if self.kind == 'propose' and self.unit is None:
            raise ValueError('propose requires one complete unit')
        if self.kind == 'inspect' and (self.unit is not None or not self.probes):
            raise ValueError('inspect requires probes and no unit')
        return self


class Check(Contract):
    aspect: str
    verdict: Judgment
    basis: Literal['task', 'schema', 'execution', 'observations']
    references: list[str] = Field(max_length=4)
    reason: str = Field(min_length=1, max_length=200)


class Review(Contract):
    original_defect: Judgment
    coverage: Judgment
    preservation: Judgment
    checks: list[Check] = Field(max_length=8)
    complete: bool
    reason: str = Field(min_length=1, max_length=240)
    probes: list[Probe] = Field(max_length=2)


def action_contract(remaining_calls, allow_inspect=True, current_sql=None, dialect='sqlite'):
    kinds = ('inspect', 'propose', 'finish') if remaining_calls > 2 and allow_inspect else ('propose', 'finish')
    @model_validator(mode='after')
    def bind_finish(self):
        if self.kind == 'finish' and self.unit is not None:
            if current_sql is None or query(self.unit.sql, dialect) != query(current_sql, dialect):
                raise ValueError('finish cannot carry a different SQL; propose a revision instead')
        return self
    return create_model('UnitAction', __base__=Action, kind=(Literal[kinds], ...),
                        __validators__={'bind_finish': bind_finish})


class FinishAction(Contract):
    kind: Literal['finish']


class InspectAction(Contract):
    kind: Literal['inspect']
    probes: list[Probe] = Field(min_length=1, max_length=2)


class ProposeAction(Contract):
    kind: Literal['propose']
    probes: list[Probe] = Field(max_length=2)
    unit: Unit


def action_wire_contract(remaining_calls, allow_inspect=True, adaptive_probes=True):
    # Nested anyOf keeps a plain object at the API boundary and encodes payload
    # exclusivity in generation, rather than retrying a cross-field validator.
    variants = FinishAction | ProposeAction
    if not adaptive_probes:
        no_probes = create_model('ProposeWithoutProbes', __base__=ProposeAction,
                                 probes=(list[Probe], Field(max_length=0)))
        variants = FinishAction | no_probes
        allow_inspect = False
    if remaining_calls > 2 and allow_inspect:
        variants = variants | InspectAction
    return create_model('UnitActionEnvelope', __base__=Contract, action=(variants, ...))


def review_contract(changes, observations, identity, per_change=True, adaptive_probes=True):
    if not per_change:
        # No per-aspect fields or list; retain the same overall judgments.
        return create_model('OverallUnitReview', __base__=Contract,
            original_defect=(Judgment, ...), coverage=(Judgment, ...), preservation=(Judgment, ...),
            complete=(bool, ...), reason=(str, Field(min_length=1, max_length=240)),
            evidence_references=(list[Literal[tuple(o['id'] for o in observations)]] if observations else list[str],
                                 Field(max_length=4 if observations else 0)),
            probes=(list[Probe], Field(max_length=2 if adaptive_probes else 0)),
            sql_id=(Literal[identity], ...))
    ids = tuple(o['id'] for o in observations)
    ref_type = Literal[ids] if ids else str
    check = create_model('UnitAspectCheck', __base__=Check,
        aspect=(Literal[tuple(changes)], ...),
        references=(list[ref_type], Field(max_length=4 if ids else 0)))
    fields = dict(sql_id=(Literal[identity], ...), checks=(list[check], Field(max_length=len(changes))))
    if not adaptive_probes:
        fields['probes'] = (list[Probe], Field(max_length=0))
    return create_model('UnitReview', __base__=Review, **fields)
