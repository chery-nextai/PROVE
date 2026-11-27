"""Process-local cardinality variants adapted from COVER sensitivity_runtime.py.

The installed PROVE modules remain untouched. Each variant has private contracts,
review and controller globals; default parameters must match ordinary replay.
"""
import ast
from functools import lru_cache
from pathlib import Path
import types

from prove.database import Database
from experiments.shared.sensitivity_parameters import Parameters

WORDS = {1:'one',2:'two',3:'three',4:'four',5:'five',8:'eight'}
SOURCE = Path(__file__).resolve().parents[2]/'src/prove'


class ContractCardinality(ast.NodeTransformer):
    def __init__(self, probes, requirements):
        self.probes, self.requirements = probes, requirements
        self.probe_fields = self.requirement_fields = 0

    def visit_Call(self, node):
        self.generic_visit(node)
        if not isinstance(node.func, ast.Name) or node.func.id != 'Field':
            return node
        for kw in node.keywords:
            if kw.arg != 'max_length':
                continue
            if isinstance(kw.value, ast.Constant) and kw.value.value == 2:
                self.probe_fields += 1
                kw.value = ast.copy_location(ast.Constant(self.probes), kw.value)
            elif isinstance(kw.value, ast.IfExp) and isinstance(kw.value.body, ast.Constant) and kw.value.body.value == 2:
                self.probe_fields += 1
                kw.value.body = ast.copy_location(ast.Constant(self.probes), kw.value.body)
            elif isinstance(kw.value, ast.Constant) and kw.value.value == 5:
                self.requirement_fields += 1
                kw.value = ast.copy_location(ast.Constant(self.requirements), kw.value)
        return node


def private_module(name):
    module = types.ModuleType('prove_experiment_'+name)
    module.__file__ = str(SOURCE/(name+'.py'))
    return module


def load(module, tree):
    exec(compile(ast.fix_missing_locations(tree),module.__file__,'exec'),module.__dict__)
    return module


class BindImports(ast.NodeTransformer):
    """Remove only selected imports to bind them to private sibling modules."""
    def __init__(self, bindings):
        self.bindings=bindings
    def visit_ImportFrom(self,node):
        if node.module not in self.bindings:return node
        names=[n for n in node.names if n.name not in self.bindings[node.module]]
        if not names:return None
        node.names=names
        return node


@lru_cache(maxsize=64)
def build_variant(parameters):
    tree=ast.parse((SOURCE/'contracts.py').read_text())
    transform=ContractCardinality(parameters.probe_cap,parameters.requirement_cap)
    tree=transform.visit(tree)
    # The extracted split-module implementation contains the same five probe fields.
    if (transform.probe_fields,transform.requirement_fields)!=(5,1):
        raise ValueError('Contract structure changed; inspect before dispatch')
    contracts=load(private_module('contracts'),tree)
    import prove.prompts as prompts
    action=prompts.ACTION_SYSTEM.replace('at most two','at most '+WORDS[parameters.probe_cap])
    review=prompts.REVIEW_SYSTEM.replace('at most two','at most '+WORDS[parameters.probe_cap])
    require=prompts.REQUIRE_SYSTEM.replace('At most five','At most '+WORDS[parameters.requirement_cap])
    stage=private_module('stages')
    stage.review_contract=contracts.review_contract;stage.REVIEW_SYSTEM=review
    tree=BindImports({'prove.contracts':{'review_contract'},'prove.prompts':{'REVIEW_SYSTEM'}}).visit(ast.parse((SOURCE/'stages.py').read_text()))
    load(stage,tree)
    module=private_module('pipeline')
    names={'Requirements','Action','action_contract','action_wire_contract'}
    module.__dict__.update({name:getattr(contracts,name) for name in names})
    module.REQUIRE_SYSTEM=require;module.ACTION_SYSTEM=action;module.review_unit=stage.review_unit
    tree=BindImports({'prove.contracts':names,'prove.prompts':{'REQUIRE_SYSTEM','ACTION_SYSTEM'},'prove.stages':{'review_unit'}}).visit(ast.parse((SOURCE/'pipeline.py').read_text()))
    load(module,tree)
    return module


class SampleDatabase(Database):
    """Change model-visible previews; retain full local rows and EX semantics."""
    def __init__(self,*args,sample_rows=5,**kwargs):
        super().__init__(*args,**kwargs)
        self.sample_rows=sample_rows
    def _execute(self,sql):
        result=super()._execute(sql)
        if result['status']=='ok':
            def cell(value):return {'blob_hex':value.hex()} if isinstance(value,bytes) else value
            result['sample']=[[cell(v) for v in row] for row in result['rows'][:self.sample_rows]]
        return result


class NoRetryClient:
    """Same single-attempt wrapper as COVER efficiency_runtime.NoRetryClient."""
    def __init__(self,client):self.client=client
    def __getattr__(self,name):return getattr(self.client,name)
    def ask_structured(self,prompt,system,schema):
        original=self.client.max_calls
        self.client.max_calls=min(original,self.client.calls+1)
        try:return self.client.ask_structured(prompt,system,schema)
        finally:self.client.max_calls=original
