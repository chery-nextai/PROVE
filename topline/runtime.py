"""Identity-bound fixed-candidate runs; reuse storage, never PROVE decision gates."""
import hashlib
from contextlib import ExitStack
import importlib
import json
import os
import platform
import importlib.metadata
from pathlib import Path

from prove.config import Settings, client_factory
from prove.data import benchmark, check_data, load_items, sha256
from prove.database import Database
from prove.runtime.runner import run_items
from prove.runtime.storage import write_json
from topline.analysis import run_health
from topline.protocol import METHODS


def source_hash(root=None):
    root = Path(root) if root else Path(__file__).parent
    digest = hashlib.sha256()
    for path in sorted(root.rglob('*')):
        if not path.is_file() or any(part in {'__pycache__','outputs','.venv','.cache'} for part in path.parts):
            continue
        if path.suffix in {'.py','.json','.md','.txt'} or path.name.upper().startswith('LICENSE'):
            digest.update(str(path.relative_to(root)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def method_repair(name, options=None):
    options = options or {}
    if name not in METHODS:
        raise ValueError('Unknown method')
    if name == 'prove':
        from prove.pipeline import repair
        return repair
    if name == 'efr':
        from prove.experiments.policies import repair
        return lambda item,db,client,**kw:repair(item,db,client,arm='iterative_repair',**kw)
    if name == 'unchanged':
        def unchanged(item,db,client,**kw):
            return dict(**item,final_sql=item['candidate_sql'],status='unchanged',execution_status='not_run',
                repair_decision='kept',trace=[],model_log=[],model_calls=0,db_calls=0,tokens={},usage_missing_calls=0)
        return unchanged
    module = importlib.import_module('topline.methods.'+name)
    if name=='maple' and 'retrieval' not in options:
        raise ValueError('Maple requires prepared retrieval resources; use run --options with its resource configuration')
    if hasattr(module,'make_repair'):
        return module.make_repair(**options)
    if options:
        raise ValueError('This method has no options')
    return module.repair


def _run(root,dataset,method,tasks,output,settings=None,options=None,resume=False,*,stack):
    root,output = Path(root).resolve(),Path(output).resolve()
    source_root=Path(__file__).parent.resolve()
    if output.is_relative_to(source_root) and not output.is_relative_to(source_root/'outputs'):
        raise ValueError('Outputs inside topline must use topline/outputs to preserve implementation identity')
    config = benchmark(root,dataset)
    if not check_data(config,deep=True)['ready']:
        raise ValueError('Frozen database hash check failed')
    selected_path = Path(tasks).resolve()
    items = load_items(selected_path)
    frozen = {r['qid']:r for r in load_items(config['tasks'],config['candidates'])}
    if any(r['qid'] not in frozen or r!=frozen[r['qid']] for r in items):
        raise ValueError('Selected tasks differ from frozen benchmark candidates')
    settings = Settings.load(settings)
    resource_client=None
    resource_identity={}
    setup=[]
    if method=='maple':
        from topline.resources import maple_provider
        from topline.methods.maple import preflight
        provider,resource_client,resource_identity=maple_provider(root,dataset,options)
        closed=[False]
        def close_resources():
            if not closed[0]:
                resource_client.close()
                closed[0]=True
        stack.callback(close_resources)
        setup_row_limit=options.get('setup_row_limit',100000)
        setup_timeout=options.get('setup_timeout',30)
        if type(setup_row_limit) is not int or setup_row_limit<1 or not isinstance(setup_timeout,(int,float)) or not 0<setup_timeout<float('inf'):
            raise ValueError('Maple setup limits must be positive and finite')
        resource_identity['setup_limits']=dict(row_limit=setup_row_limit,timeout=setup_timeout)
        def bind_setup(db):
            db.maple_setup_row_limit=setup_row_limit
            db.maple_setup_timeout=setup_timeout
            return db
        for name in sorted({r['db_id'] for r in items}):
            from topline.methods.maple.index_identity import bind_database
            db=bind_setup(Database(config['db_root']/name/(name+'.sqlite')))
            bind_database(root/options['path'],dataset,name,db)
            setup.append(dict(db_id=name,**preflight(name,db,provider)))
        repair=method_repair(method,dict(retrieval=provider))
    else:
        repair = method_repair(method,options)
    if method!='unchanged':
        algorithm=repair
        def repair(item,db,client,**kw):
            # One actually executed metadata interface request is shared by all
            # methods. Internal PRAGMAs belong to that snapshot, not free probes.
            db.schema()
            db.topline_metadata_precharged=True
            result=algorithm(item,db,client,**kw)
            result['shared_schema_requests']=1
            result.setdefault('trace',[]).insert(0,dict(stage='shared_schema',charged_requests=1,
                scope='metadata interface snapshot; internal metadata reads not separate probes'))
            return result
    databases={name:sha256(config['db_root']/name/(name+'.sqlite')) for name in sorted({r['db_id'] for r in items})}
    identity = dict(dataset=dataset,dialect='sqlite',method=method,topline_sha256=source_hash(),
        environment=dict(python=platform.python_version(),dependencies={n:importlib.metadata.version(n)
            for n in ['pydantic','sqlglot','sqlparse','func-timeout','tqdm']}),
        selected_sha256=sha256(selected_path),databases=databases,options=options or {},resources=resource_identity,
        schema_accounting='shared_precharged_interface_snapshot_v1',
        model=os.environ.get('PROVE_MODEL') if method!='unchanged' else None,
        base_url_sha256=hashlib.sha256(os.environ.get('PROVE_BASE_URL','').encode()).hexdigest() if method!='unchanged' else None)
    factory = client_factory(settings) if method!='unchanged' else lambda:None
    def database_factory(name):
        db=Database(config['db_root']/name/(name+'.sqlite'),timeout=settings.query_timeout,
            row_limit=settings.row_limit,max_calls=settings.max_db_calls,max_evidence_bytes=settings.max_evidence_bytes)
        return bind_setup(db) if method=='maple' else db
    rows = run_items(items,output,settings,factory,database_factory,identity=identity,repair_fn=repair,resume=resume)
    if resource_client is not None:
        close_resources()
    if resource_client is not None:
        from topline.resources import local_identity
        if local_identity(root/options['path'])!=resource_identity['index_files'] or local_identity(root/options['model_cache'])!=resource_identity['model_files']:
            raise RuntimeError('Maple retrieval resources changed during run; outputs retained for audit')
    if setup:
        write_json(output/'setup.json',dict(resources=resource_identity,databases=setup))
    if source_hash()!=identity['topline_sha256']:
        raise RuntimeError('Topline implementation changed during run; keep outputs for audit')
    for name,digest in databases.items():
        if sha256(config['db_root']/name/(name+'.sqlite'))!=digest:
            raise RuntimeError('Database changed during run')
    health=run_health(rows)
    write_json(output/'health.json',health)
    return health


def run(root,dataset,method,tasks,output,settings=None,options=None,resume=False):
    with ExitStack() as stack:
        return _run(root,dataset,method,tasks,output,settings,options,resume,stack=stack)
