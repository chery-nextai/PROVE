"""Explicit Qdrant/FastEmbed value retrieval; never pretend missing indexes are empty results."""
from threading import Lock
import hashlib
import json


class RetrievalUnavailable(RuntimeError):
    pass


class CaseRetrieval:
    def __init__(self, provider):
        self.provider=provider
        self.calls=0

    def validate(self, db_id):
        self.provider.validate(db_id)

    def validate_schema(self,db_id,schema):
        return self.provider.validate_schema(db_id,schema)

    def query(self, db_id, table, column, text, top_k=3):
        self.calls+=1
        return self.provider.query(db_id,table,column,text,top_k)


class QdrantRetrieval:
    """Use immutable prebuilt collections. Constructor does not start a service.

    client is injectable for offline tests. set_model is deliberately deferred to
    the caller/CLI so a check cannot silently download embedding weights.
    """
    def __init__(self, client, dataset, split='DEV', *, embedding_model='BAAI/bge-small-en', verify_documents=True):
        if not dataset or not split:raise ValueError('dataset and split are required')
        self.client,self.dataset,self.split=client,dataset,split
        self.embedding_model=embedding_model
        self.verify_documents=verify_documents
        self._verified={}
        self._fingerprints={}
        self._lock=Lock()

    def collection(self,db_id,table,column):
        return f'{self.dataset}.{self.split}.{db_id}.{table}.{column}.distinct_val'

    def validate(self,db_id):
        if db_id not in self._verified:
            raise RetrievalUnavailable('Maple value indexes must be checked against all mined columns before running '+db_id)

    def validate_schema(self,db_id,schema):
        """Require each eligible, nonempty value index and exact expected count."""
        fingerprint=hashlib.sha256(json.dumps({table:{column:sorted(info['distinct_val']) for column,info in columns.items() if info.get('distinct_val')} for table,columns in schema.items()},sort_keys=True).encode()).hexdigest()
        names={}
        with self._lock:
            if self._fingerprints.get(db_id)==fingerprint:return
            for table,columns in schema.items():
                for column,info in columns.items():
                    values=info.get('distinct_val')
                    if not values:continue
                    collection=self.collection(db_id,table,column)
                    if not self.client.collection_exists(collection):
                        raise RetrievalUnavailable('Missing Maple collection: '+collection)
                    details=self.client.get_collection(collection)
                    vectors=details.config.params.vectors
                    key='fast-bge-small-en'
                    if not isinstance(vectors,dict) or key not in vectors or vectors[key].size!=384 or str(vectors[key].distance).lower()!='cosine':
                        raise RetrievalUnavailable('Maple vector model dimensions/distance differ: '+collection)
                    count=details.points_count
                    if count!=len(values):raise RetrievalUnavailable('Maple collection count mismatch: '+collection)
                    if self.verify_documents:
                        stored=set();offset=None
                        while True:
                            points,offset=self.client.scroll(collection_name=collection,limit=256,offset=offset,with_payload=True,with_vectors=False)
                            stored.update(str(point.payload['document']) for point in points)
                            if offset is None:break
                        if stored!=set(values):raise RetrievalUnavailable('Maple indexed documents differ from database: '+collection)
                    names[(table.lower(),column.lower())]=collection
            self._verified[db_id]=names
            self._fingerprints[db_id]=fingerprint

    def query(self,db_id,table,column,text,top_k=3):
        self.validate(db_id)
        collection=self._verified[db_id].get((table.lower(),column.lower()))
        if collection is None:raise RetrievalUnavailable('Unverified Maple value column')
        with self._lock:
            result=self.client.query(collection_name=collection,query_text=str(text),limit=top_k)
        return [(r.metadata['document'],r.score) for r in result]
