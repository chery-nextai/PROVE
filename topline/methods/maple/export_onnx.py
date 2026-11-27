"""Offline FP32 re-export of the pinned original BGE model; never the GCS artifact."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import socket

REVISION = '2275a7bdee235e9b4f01fa73aa60d3311983cfea'
FILES = ('config.json', 'tokenizer.json', 'tokenizer_config.json', 'special_tokens_map.json', 'vocab.txt')
TOLERANCES = {'raw_atol': 1e-4, 'raw_rtol': 1e-4, 'normalized_max_abs': 1e-5, 'min_cosine': .99999}
SOURCE_MANIFEST = Path(__file__).with_name('bge-small-en-source.json')


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


@contextmanager
def no_network():
    """Fail rather than accidentally fetching a fallback artifact."""
    from unittest.mock import patch
    def denied(*args, **kwargs):
        raise RuntimeError('Network forbidden during offline model export/validation')
    with patch.object(socket.socket, 'connect', denied), patch.object(socket, 'create_connection', denied):
        yield


def source_hashes(source):
    return {p.relative_to(source).as_posix(): sha256(p)
            for p in sorted(source.rglob('*')) if p.is_file()}


def require_source(source):
    source = Path(source).absolute()
    if any(p.is_symlink() for p in (source, *source.parents)):
        raise ValueError('Source path must not contain symlinks')
    if source.name != REVISION:
        raise ValueError(f'Expected pinned snapshot directory {REVISION}')
    pinned = json.loads(SOURCE_MANIFEST.read_text())
    if pinned['revision'] != REVISION or pinned['model'] != 'BAAI/bge-small-en':
        raise ValueError('Invalid trusted source manifest identity')
    if any(p.is_symlink() for p in source.rglob('*')):
        raise ValueError('Source snapshot must not contain symlinks')
    actual = {p.relative_to(source).as_posix() for p in source.rglob('*') if p.is_file()}
    expected = set(pinned['files'])
    if actual != expected:
        raise ValueError(f'Source file set differs: missing={sorted(expected-actual)}, extra={sorted(actual-expected)}')
    for name, spec in pinned['files'].items():
        path = source / name
        if path.stat().st_size != spec['size']:
            raise ValueError(f'Source size mismatch: {name}')
        if spec['algorithm'] == 'sha256':
            digest = sha256(path)
        elif spec['algorithm'] == 'git_blob_sha1':
            h = hashlib.sha1(f'blob {spec["size"]}\0'.encode())
            h.update(path.read_bytes())
            digest = h.hexdigest()
        else:
            raise ValueError(f'Unsupported source hash algorithm: {spec["algorithm"]}')
        if digest != spec['digest']:
            raise ValueError(f'Source hash mismatch: {name}')
    config = json.loads((source / 'config.json').read_text())
    if config.get('model_type') != 'bert' or config.get('hidden_size') != 384:
        raise ValueError('Expected original BGE small BERT with hidden_size 384')
    return source.resolve()


def export(source, output):
    source = require_source(source)
    output = Path(output).resolve()
    if output.name != 'fast-bge-small-en':
        raise ValueError('Output directory must be named fast-bge-small-en')
    if output.exists():
        raise FileExistsError(f'Refusing to overwrite {output}')
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    os.environ['HF_HOME'] = str(output.parent / '.hf-offline')
    os.environ['TOKENIZERS_PARALLELISM'] = 'false'
    import numpy as np
    import torch
    import onnx
    import onnxruntime as ort
    from transformers import AutoModel, AutoTokenizer
    from fastembed import TextEmbedding
    from fastembed.text.onnx_embedding import OnnxTextEmbedding
    import fastembed.text.onnx_embedding as fe_source
    import fastembed.text.onnx_text_model as fe_text_source
    import fastembed.common.preprocessor_utils as fe_tokenizer_source
    torch.set_num_threads(2)
    with no_network():
        tokenizer = AutoTokenizer.from_pretrained(source, local_files_only=True, trust_remote_code=False)
        model = AutoModel.from_pretrained(source, local_files_only=True, trust_remote_code=False,
                                          use_safetensors=True, attn_implementation='eager').cpu().float().eval()
        class LastHidden(torch.nn.Module):
            def __init__(self, base):
                super().__init__()
                self.base = base
            def forward(self, input_ids, attention_mask, token_type_ids):
                return self.base(input_ids=input_ids, attention_mask=attention_mask,
                                 token_type_ids=token_type_ids, return_dict=False)[0]
        wrapped = LastHidden(model).eval()
        dummy = tokenizer(['export sample', 'SQL column value'], padding=True, return_tensors='pt')
        output.mkdir(parents=True)
        for name in FILES:
            shutil.copyfile(source / name, output / name)
        names = ['input_ids', 'attention_mask', 'token_type_ids']
        path = output / 'model_optimized.onnx'
        with torch.inference_mode():
            torch.onnx.export(wrapped, tuple(dummy[n] for n in names), str(path),
                input_names=names, output_names=['last_hidden_state'], opset_version=17,
                dynamic_axes={n: {0:'batch', 1:'sequence'} for n in names + ['last_hidden_state']},
                do_constant_folding=True, dynamo=False)
        onnx.checker.check_model(str(path))
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        session = ort.InferenceSession(str(path), sess_options=options, providers=['CPUExecutionProvider'])
        fast = TextEmbedding('BAAI/bge-small-en', cache_dir=str(output.parent), threads=2,
                             providers=['CPUExecutionProvider'], local_files_only=True)
        batches = [[''], ['SELECT customer_id FROM orders', '2026-11-25 123.45 -9', 'New York'],
                   ['short', 'database column value ' * 220], ['alpha beta ' * 255]]
        checks = []
        all_torch, all_fast = [], []
        def norm(a):
            return a / np.linalg.norm(a, axis=1, keepdims=True)
        for texts in batches:
            encoded = tokenizer(texts, padding=True, truncation=True, max_length=512, return_tensors='pt')
            inputs = {n: encoded[n].numpy().astype(np.int64) for n in names}
            fe_encoded = fast.model.tokenize(texts)
            np.testing.assert_array_equal(inputs['input_ids'], np.asarray([e.ids for e in fe_encoded]))
            np.testing.assert_array_equal(inputs['attention_mask'], np.asarray([e.attention_mask for e in fe_encoded]))
            with torch.inference_mode():
                reference = wrapped(*(encoded[n] for n in names)).numpy()
            actual = session.run(['last_hidden_state'], inputs)[0]
            np.testing.assert_allclose(actual, reference, atol=TOLERANCES['raw_atol'], rtol=TOLERANCES['raw_rtol'])
            expected = norm(reference[:,0])
            embedded = np.asarray(list(fast.embed(texts, batch_size=len(texts))))
            queried = np.asarray(list(fast.query_embed(texts, batch_size=len(texts))))
            # Preserve 0.3.6's two independent isinstance branches for strings.
            # Qdrant consumes the first vector; trailing character vectors are upstream behavior.
            query_first = np.asarray([next(iter(fast.query_embed(text))) for text in texts])
            np.testing.assert_allclose(embedded, expected, atol=TOLERANCES['normalized_max_abs'], rtol=0)
            np.testing.assert_allclose(queried, expected, atol=TOLERANCES['normalized_max_abs'], rtol=0)
            np.testing.assert_allclose(query_first, expected, atol=TOLERANCES['normalized_max_abs'], rtol=0)
            cosine = np.sum(norm(embedded) * expected, axis=1)
            if float(cosine.min()) < TOLERANCES['min_cosine']:
                raise AssertionError('Cosine below declared threshold')
            checks.append({'texts': texts, 'character_lengths': list(map(len,texts)),
                'token_shape': list(inputs['input_ids'].shape), 'raw_max_abs':float(np.max(np.abs(actual-reference))),
                'normalized_max_abs':float(np.max(np.abs(embedded-expected))),
                'query_max_abs':float(np.max(np.abs(queried-expected))), 'min_cosine':float(cosine.min())})
            checks[-1]['query_string_first_max_abs'] = float(np.max(np.abs(query_first-expected)))
            all_torch.extend(expected)
            all_fast.extend(embedded)
        a, b = np.asarray(all_torch), np.asarray(all_fast)
        sim_a, sim_b = a @ a.T, b @ b.T
        np.fill_diagonal(sim_a, -2)
        np.fill_diagonal(sim_b, -2)
        np.testing.assert_array_equal(sim_a.argmax(1), sim_b.argmax(1))
        np.testing.assert_array_equal(np.argsort(sim_a,axis=1), np.argsort(sim_b,axis=1))
        if not any(c['token_shape'][1] == 512 for c in checks):
            raise AssertionError('Missing 512-token truncation coverage')
        manifest = {'status':'validated', 'artifact_kind':'local_fp32_reexport_not_original_gcs',
            'qualification':'Original FastEmbed GCS tarball unavailable (HTTP 403); no byte equivalence claimed.',
            'source':{'model':'BAAI/bge-small-en','revision':REVISION,'path':str(source),
                      'trusted_manifest_sha256':sha256(SOURCE_MANIFEST),
                      'hashes':source_hashes(source)},
            'export':{'opset':17,'dtype':'float32','device':'cpu','attention':'eager','pooling':'CLS then L2',
                      'script_sha256':sha256(__file__), 'dynamic_axes':['batch','sequence']},
            'versions':{n:importlib.metadata.version(n) for n in ['torch','transformers','tokenizers','safetensors','numpy','onnx','onnxruntime','fastembed']},
            'fastembed_source_hashes':{Path(m.__file__).name:sha256(m.__file__) for m in [fe_source,fe_text_source,fe_tokenizer_source]},
            'artifacts':{p.name:sha256(p) for p in sorted(output.iterdir()) if p.is_file()},
            'validation':{'network':'socket connections blocked','tolerances':TOLERANCES,'batches':checks,
                          'similarity_max_abs':float(np.max(np.abs(sim_a-sim_b))),
                          'nearest_neighbors_equal':True,'complete_similarity_rankings_equal':True,
                          'query_api':'list input and first result of string input; upstream 0.3.6 string double-branch behavior retained; no implicit query prefix'}}
        (output / 'export-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    result = export(args.source,args.output)
    print(json.dumps({'manifest':str(args.output / 'export-manifest.json'),'status':result['status']}))


if __name__ == '__main__':
    main()
