"""Build value indexes in an explicitly selected Qdrant service, never the source service.

Without --apply this reads only local SQLite and reports the required collections.
With --apply it may download embedding weights and write NEW Qdrant collections.
It never deletes/replaces collections. Partial collections must be inspected and
removed explicitly by their owner before retrying; successful existing collections
are verified against database documents.
"""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path

from prove.data import sha256
from prove.database import Database
from .support import get_or_create_db
from .retrieval import QdrantRetrieval,RetrievalUnavailable
from .embedding import inspect_cache,set_local_model
from .index_identity import bind_index,bind_database


def build_indexes(mapledb,client,*,dataset,split='DEV',batch_size=32,progress=None):
    """Build/verify complete value collections; never replace partial collections."""
    if type(batch_size) is not int or batch_size<1:raise ValueError('Invalid embedding batch size')
    entries=[]
    for table,columns in mapledb.schema.items():
        for column,info in columns.items():
            values=info.get('distinct_val')
            if not values:continue
            values=sorted(values)
            name=f'{dataset}.{split}.{mapledb.db_id}.{table}.{column}.distinct_val'
            if not client.collection_exists(name):
                client.add(collection_name=name,documents=values,
                    metadata=[dict(dataset=dataset,data_split=split,db_id=mapledb.db_id,table_name=table,column_name=column) for _ in values],
                    batch_size=batch_size)
            # Validate documents even for previously existing collections before
            # considering a resume successful. Partial collections are refused.
            provider=QdrantRetrieval(client,dataset,split)
            provider.validate_schema(mapledb.db_id,{table:{column:info}})
            entry=dict(name=name,count=len(values),documents_sha256=hashlib.sha256(json.dumps(values,ensure_ascii=False).encode()).hexdigest())
            entries.append(entry)
            if progress:progress(entry)
    QdrantRetrieval(client,dataset,split).validate_schema(mapledb.db_id,mapledb.schema)
    return entries


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',type=Path,required=True)
    parser.add_argument('--db-id',required=True)
    parser.add_argument('--dataset',required=True,choices=['SPIDER','BIRD'])
    parser.add_argument('--split',default='DEV')
    parser.add_argument('--path',type=Path,help='New isolated local Qdrant directory; starts no service')
    parser.add_argument('--model-cache',type=Path,help='FastEmbed download/cache directory')
    parser.add_argument('--url',help='New isolated Qdrant endpoint, e.g. http://127.0.0.1:6335')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--row-limit',type=int,default=100000)
    parser.add_argument('--timeout',type=float,default=30)
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--batch-size',type=int,default=32)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Choose a new output manifest; no overwrite')
    before=sha256(args.database)
    db=Database(args.database,timeout=args.timeout,row_limit=args.row_limit)
    db.maple_setup_row_limit=args.row_limit
    db.maple_setup_timeout=args.timeout
    mapledb=get_or_create_db(args.db_id,db)
    collections=[]
    for table,columns in mapledb.schema.items():
        for column,info in columns.items():
            values=info.get('distinct_val')
            if not values:continue
            ordered=sorted(values)
            collections.append(dict(name=f'{args.dataset}.{args.split}.{args.db_id}.{table}.{column}.distinct_val',table=table,column=column,count=len(values),documents_sha256=hashlib.sha256(json.dumps(ordered,ensure_ascii=False).encode()).hexdigest()))
    report=dict(database_sha256=before,db_id=args.db_id,dataset=args.dataset,split=args.split,embedding_model='BAAI/bge-small-en',collections=collections,total_distinct_values=sum(entry['count'] for entry in collections),setup_db_calls=getattr(db,'maple_setup_calls',0),setup_seconds=getattr(db,'maple_setup_seconds',0),setup_log=getattr(db,'maple_setup_log',[]),applied=False)
    if args.apply:
        if bool(args.url)==bool(args.path):raise ValueError('--apply requires exactly one explicit isolated --path or --url')
        from urllib.parse import urlsplit
        parsed=urlsplit(args.url) if args.url else None
        if parsed and (parsed.scheme not in {'http','https'} or parsed.username or parsed.query):
            raise ValueError('Expected an HTTP(S) endpoint without credentials/query')
        if args.model_cache is None:raise ValueError('An explicit prepared --model-cache is required')
        report['embedding']=inspect_cache(args.model_cache)
        if args.path is None:raise ValueError('Validated re-export setup requires isolated local --path storage')
        report['index_provenance']=bind_index(args.path,args.model_cache,create=True)
        bind_database(args.path,'spider' if args.dataset=='SPIDER' else 'bird-sqlite',args.db_id,db,create=True)
        from qdrant_client import QdrantClient
        client=QdrantClient(path=str(args.path)) if args.path else QdrantClient(url=args.url)
        try:
            set_local_model(client,args.model_cache)
            build_indexes(mapledb,client,dataset=args.dataset,split=args.split,batch_size=args.batch_size)
            report.update(applied=True,resource_kind='local_qdrant' if args.path else 'qdrant_service',package_versions={n:importlib.metadata.version(n) for n in ['qdrant-client','fastembed']})
        finally:
            client.close()
        if args.model_cache and args.model_cache.exists():
            report['model_cache_files']={str(path.relative_to(args.model_cache)):sha256(path) for path in sorted(args.model_cache.rglob('*')) if path.is_file()}
        if args.path and args.path.exists():
            report['qdrant_files']={str(path.relative_to(args.path)):sha256(path) for path in sorted(args.path.rglob('*')) if path.is_file() and path.name!='.lock'}
    after=sha256(args.database)
    if before!=after:raise RuntimeError('Database changed during index setup')
    report['database_unchanged']=True
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x') as output:json.dump(report,output,ensure_ascii=False,indent=2);output.write('\n')
    print(json.dumps(dict(collections=len(collections),applied=report['applied'],database_unchanged=True,output=str(args.output))))

if __name__=='__main__':main()
