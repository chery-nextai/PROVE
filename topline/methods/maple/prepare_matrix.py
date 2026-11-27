"""Prepare isolated complete Maple indexes for selected frozen SQLite datasets."""
import argparse
import json
from pathlib import Path
import time

from prove.data import benchmark,check_data,load_items,sha256
from prove.database import Database
from prove.runtime.runner import run_lock
from prove.runtime.storage import write_json
from topline.resources import local_identity
from .embedding import inspect_cache,MODEL,set_local_model
from .prepare import build_indexes
from .support import get_or_create_db,check_nlp_resources
from .index_identity import bind_index,bind_database


def prepare(root,output,index,cache,datasets,*,row_limit=1000000,timeout=30,batch_size=32):
    root,output,index,cache=map(lambda p:Path(p).resolve(),(root,output,index,cache))
    if not datasets or set(datasets)-{'spider','bird-sqlite'}:raise ValueError('Invalid datasets')
    if type(row_limit) is not int or row_limit<1 or not 0<timeout<float('inf'):
        raise ValueError('Positive finite setup limits required')
    embedding=inspect_cache(cache)
    nlp=check_nlp_resources()
    model_files=local_identity(cache)
    databases=[]
    for dataset in datasets:
        config=benchmark(root,dataset)
        if not check_data(config,deep=True)['ready']:raise ValueError('Database integrity check failed')
        for name in sorted({r['db_id'] for r in load_items(config['tasks'],config['candidates'])}):
            path=config['db_root']/name/(name+'.sqlite')
            databases.append((dataset,name,path,sha256(path)))
    identity=dict(index=str(index),cache=str(cache),embedding=embedding,nlp=nlp,model_files=model_files,
        mining_sha256=sha256(Path(__file__).with_name('support.py')),
        row_limit=row_limit,timeout=timeout,batch_size=batch_size,
        databases=[dict(dataset=d,db_id=n,sha256=h) for d,n,p,h in databases])
    with run_lock(output):
        manifest=output/'manifest.json'
        if manifest.exists():
            if json.loads(manifest.read_text())!=identity:raise ValueError('Preparation identity changed')
        else:
            if any(p.name!='.lock' for p in output.iterdir()):raise ValueError('Output has no preparation identity')
            write_json(manifest,identity)
        bind_index(index,cache,create=True)
        from qdrant_client import QdrantClient
        client=QdrantClient(path=str(index))
        records=[];started=time.monotonic()
        try:
            set_local_model(client,cache)
            for dataset,name,path,digest in databases:
                db=Database(path)
                db.maple_setup_row_limit=row_limit;db.maple_setup_timeout=timeout
                bind_database(index,dataset,name,db,create=True)
                print('mining '+dataset+'/'+name,flush=True)
                facts=get_or_create_db(name,db)
                entries=build_indexes(facts,client,dataset='SPIDER' if dataset=='spider' else 'BIRD',batch_size=batch_size,
                    progress=lambda e:print('verified '+e['name']+' '+str(e['count']),flush=True))
                if sha256(path)!=digest:raise RuntimeError('Database changed during setup')
                record=dict(dataset=dataset,db_id=name,database_sha256=digest,collections=entries,
                    setup_calls=getattr(db,'maple_setup_calls',0),setup_seconds=getattr(db,'maple_setup_seconds',0),
                    setup_log=getattr(db,'maple_setup_log',[]),database_unchanged=True)
                records.append(record);write_json(output/(dataset+'-'+name+'.json'),record)
                write_json(output/'progress.json',dict(status='running',completed_databases=len(records),
                    expected_databases=len(databases),documents=sum(e['count'] for r in records for e in r['collections'])))
        except Exception as exc:
            write_json(output/'health.json',dict(status='failed',error_type=type(exc).__name__,
                completed_databases=len(records),seconds=time.monotonic()-started))
            raise
        finally:client.close()
        if local_identity(cache)!=model_files:raise RuntimeError('Embedding cache changed during setup')
        for dataset,name,path,digest in databases:
            if sha256(path)!=digest:raise RuntimeError('Database changed during setup')
        result=dict(status='validated',databases=len(records),collections=sum(len(r['collections']) for r in records),
            documents=sum(e['count'] for r in records for e in r['collections']),seconds=time.monotonic()-started,
            database_unchanged=True,index_files=local_identity(index),model_files=model_files,embedding=embedding)
        write_json(output/'health.json',result)
        return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path.cwd())
    parser.add_argument('--datasets',nargs='+',choices=['spider','bird-sqlite'],required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--path',type=Path,required=True)
    parser.add_argument('--model-cache',type=Path,required=True)
    parser.add_argument('--row-limit',type=int,default=1000000)
    parser.add_argument('--timeout',type=float,default=30)
    parser.add_argument('--batch-size',type=int,default=32)
    args=parser.parse_args()
    result=prepare(args.root,args.output,args.path,args.model_cache,args.datasets,
        row_limit=args.row_limit,timeout=args.timeout,batch_size=args.batch_size)
    print(json.dumps({k:v for k,v in result.items() if k not in {'index_files','model_files','embedding'}},indent=2))


if __name__=='__main__':main()
