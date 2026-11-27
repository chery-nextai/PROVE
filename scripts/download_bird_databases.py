"""Fetch pinned public BIRD database layers only. Never translates SQL or starts a service."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
expected_paths = {}

def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def curl(url, destination, headers=(), byte_range=None):
    command = ["curl", "--silent", "--show-error", "--location", "--fail",
               "--retry", "3", "--retry-all-errors", "--retry-delay", "2",
               "--connect-timeout", "30", "--max-time", "1200"]
    if byte_range is not None:
        start, end = byte_range
        command.extend(["--range", f"{start}-{end}", "--max-filesize", str(end - start + 1)])
    for header in headers:
        command.extend(["--header", header])
    result = subprocess.run(command + ["--output", str(destination), url], capture_output=True)
    if result.returncode:
        # Do not put authorization headers in exception messages.
        raise RuntimeError(f"Public download failed ({result.returncode}): {result.stderr.decode().strip()}")

def download_layer(url, destination, size, headers):
    """Fetch bounded ranges concurrently; the caller verifies the whole layer digest."""
    chunk_size = 4 * 1024 * 1024
    with tempfile.TemporaryDirectory(prefix="prove-bird-parts-") as folder:
        folder = Path(folder)

        def fetch_part(start):
            end = min(start + chunk_size, size) - 1
            path = folder / str(start)
            curl(url, path, headers, (start, end))
            if path.stat().st_size != end - start + 1:
                raise RuntimeError("Incomplete registry range download")
            return path

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            parts = list(pool.map(fetch_part, range(0, size, chunk_size)))
        with destination.open("wb") as output:
            for path in parts:
                with path.open("rb") as source:
                    shutil.copyfileobj(source, output)

def install(source, destination):
    if destination.exists():
        if sha256(source) != sha256(destination):
            raise RuntimeError(f"Existing file differs; refusing overwrite: {destination}")
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Publish a fully checked same-filesystem file without replacing user data.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".prove-seed-", delete=False) as dst:
            temporary = Path(dst.name)
            with source.open("rb") as src:
                shutil.copyfileobj(src, dst)
            dst.flush()
            os.fsync(dst.fileno())
        if sha256(temporary) != sha256(source):
            raise RuntimeError("Copied seed hash mismatch")
        try:
            os.link(temporary, destination)
        except FileExistsError:
            if sha256(destination) != sha256(temporary):
                raise RuntimeError(f"Existing file differs; refusing overwrite: {destination}")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

def fetch_seed(record, expected):
    relative = record["target"]
    if relative not in expected:
        raise RuntimeError(f"Seed missing from frozen SHA256SUMS: {relative}")
    target = ROOT / 'data' / ('bird-' + record['dialect']) / 'database' / expected_paths[relative]
    if target.exists():
        if sha256(target) != expected[relative]:
            raise RuntimeError(f"Existing database differs: {relative}")
        print(f"Verified existing: {record['dialect']}/{record['db_id']}", flush=True)
        return
    with tempfile.TemporaryDirectory(prefix="prove-bird-seed-") as folder:
        folder = Path(folder)
        token_file = folder / "public-token.json"
        repository = record["repository"]
        curl("https://auth.docker.io/token?service=registry.docker.io&scope=repository:"
             + repository + ":pull", token_file)
        token = json.loads(token_file.read_text())["token"]
        layer = folder / "layer.tar.gz"
        download_layer(f"https://registry-1.docker.io/v2/{repository}/blobs/{record['seed_layer_digest']}",
                       layer, record["seed_layer_bytes"], [f"Authorization: Bearer {token}"])
        if "sha256:" + sha256(layer) != record["seed_layer_digest"]:
            raise RuntimeError(f"Registry layer hash mismatch: {relative}")
        # Read one named regular member; no general tar extraction or path traversal.
        with tarfile.open(layer, "r:gz") as archive:
            member = archive.getmember(record["member"])
            if not member.isfile():
                raise RuntimeError(f"Seed is not a regular file: {relative}")
            seed = folder / "seed"
            with archive.extractfile(member) as src, seed.open("wb") as dst:
                shutil.copyfileobj(src, dst)
        if sha256(seed) != expected[relative]:
            raise RuntimeError(f"Frozen seed hash mismatch: {relative}")
        install(seed, target)
    print(f"Downloaded: {record['dialect']}/{record['db_id']}", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dialect', required=True, choices=('sqlite','mysql','postgresql'))
    p.add_argument('--list', action='store_true', help='List pinned layer locations without downloading')
    args = p.parse_args()
    manifest = json.loads((ROOT/'data/manifests'/('bird-'+args.dialect+'.json')).read_text())
    lock = json.loads((ROOT/'data/manifests/bird.lock.json').read_text())
    expected = {}
    for entry in manifest['databases'].values():
        expected[entry['source_path']] = entry['sha256']
        expected_paths[entry['source_path']] = entry['file']
    selected = [r for r in lock['images'] if r['dialect'] == args.dialect]
    if args.list:
        print(json.dumps([dict(db_id=r['db_id'], repository=r['repository'], tag=r['tag'],
            url='https://registry-1.docker.io/v2/'+r['repository']+'/blobs/'+r['seed_layer_digest'],
            layer_digest=r['seed_layer_digest'], bytes=r['seed_layer_bytes']) for r in selected], indent=2))
        return
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for future in concurrent.futures.as_completed([pool.submit(fetch_seed,r,expected) for r in selected]):
            future.result()
    print('All pinned '+args.dialect+' database files verified; no service was started.')


if __name__ == '__main__':
    main()
