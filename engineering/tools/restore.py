"""Rebuild the pinned Windows runtime from public upstream releases or an offline cache."""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.parse import urlsplit
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
LIMIT = 120 * 1024 * 1024


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verified(path, expected):
    return path.is_file() and not path.is_symlink() and digest(path) == expected


def target(root, name):
    if not name or "\\" in name or ":" in name or any(
        s in ("", ".", "..") for s in name.split("/")
    ):
        raise ValueError(f"Invalid manifest path {name!r}")
    dest = root / name
    if dest.is_symlink() or not dest.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Path outside installation: {name}")
    return dest


def install(stream, destination, expected):
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=destination.parent, delete=False)
    partial = Path(tmp.name)
    try:
        with tmp:
            size = 0
            while block := stream.read(1024 * 1024):
                size += len(block)
                if size > LIMIT:
                    raise ValueError(f"Artifact exceeds limit: {destination.name}")
                tmp.write(block)
        if not verified(partial, expected):
            raise ValueError(f"Digest mismatch: {destination.name}")
        os.replace(partial, destination)
    finally:
        partial.unlink(missing_ok=True)


def fetch(cache, key, url, offline):
    if not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("Bad cache key")
    path = target(cache, key)
    if verified(path, key):
        return path
    location = urlsplit(url)
    if location.scheme != "https" or location.netloc not in {"github.com", "repo.maven.apache.org"}:
        raise ValueError("Unexpected distribution source")
    # An air-gapped machine may also use original upstream filenames.
    named = target(cache, location.path.rsplit("/", 1)[1])
    if verified(named, key):
        return named
    if offline:
        raise FileNotFoundError(f"Offline cache missing or corrupt: {named.name} ({key})")
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "NRTS-engineering-setup/1.2.0"})
            with urllib.request.urlopen(req, timeout=90) as response:
                if urlsplit(response.geturl()).scheme != "https":
                    raise ValueError("Unexpected redirect")
                install(response, path, key)
            return path
        except (OSError, TimeoutError, ValueError) as error:
            if attempt == 3:
                raise RuntimeError(f"Unable to restore {url} ({error})") from error
            time.sleep(2 ** attempt)


def prepare(cache, offline=False, verify_only=False, jobs=5):
    expected = json.loads((RUNTIME / "checksums.json").read_bytes())
    sources = json.loads((ROOT / "tools/runtime.lock.json").read_bytes())
    outputs = [n for obj in sources.values() for n in obj["outputs"]]
    if len(outputs) != len(set(outputs)) or set(outputs) - expected.keys():
        raise ValueError("Runtime manifest and source lock disagree")
    to_install = {name for name, h in expected.items() if not verified(target(RUNTIME, name), h)}
    missing = to_install if verify_only else to_install.difference(outputs)
    if missing:
        raise ValueError("Missing or modified repository files: " + ", ".join(sorted(missing)[:6]))

    def restore(item):
        h, obj = item
        parts = {n: member for n, member in obj["outputs"].items() if n in to_install}
        if not parts:
            return 0
        asset = fetch(cache, h, obj["url"], offline)
        if all(v is None for v in parts.values()):
            for n in parts:
                with asset.open("rb") as src:
                    install(src, target(RUNTIME, n), expected[n])
        else:
            with zipfile.ZipFile(asset) as archive:
                for n, member in parts.items():
                    with archive.open(member) as src:
                        install(src, target(RUNTIME, n), expected[n])
        return len(parts)

    if to_install:
        print(f"Restoring {len(to_install)} runtime files. Already verified files will be reused.", flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = [pool.submit(restore, item) for item in sources.items()]
            count = 0
            try:
                for future in concurrent.futures.as_completed(futures):
                    count += future.result()
                    if count % 25 == 0 or count == len(to_install):
                        print(f"{count}/{len(to_install)}", flush=True)
            except BaseException:
                for future in futures:
                    future.cancel()
                raise
    for name, h in expected.items():
        if not verified(target(RUNTIME, name), h):
            raise ValueError(f"Runtime verification failed: {name}")
    print(f"Runtime verified: {len(expected)} files.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, default=ROOT / ".cache/assets")
    p.add_argument("--offline", action="store_true", help="Only use verified local archives")
    p.add_argument("--check", action="store_true", help="Verify runtime without writing")
    p.add_argument("--jobs", type=int, choices=range(1, 13), default=5)
    args = p.parse_args()
    prepare(args.cache.resolve(), args.offline, args.check, args.jobs)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, zipfile.BadZipFile) as exc:
        sys.exit(f"Setup stopped. {exc}")

