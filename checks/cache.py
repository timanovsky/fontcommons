"""Reuse successful main inspections, never publisher binaries or failed checks."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile
from zlib import error as ZlibError

from checks.catalog import ROOT, blocked, digest, inspection_key, load, read
from checks.writing import images

MAX_AGE = 24 * 3600
PINNED = re.compile(r"https://raw\.githubusercontent\.com/[^/]+/[^/]+/[0-9a-f]{40}/")


def pinned(entry: dict) -> bool:
    return all(PINNED.match(entry[field]) for field in ("url", "notice"))


def verifier() -> str:
    # Bind to the actual installed tools and signature files, even when the
    # Dockerfile hasn't changed. freshclam.dat is transient updater state.
    files = {}
    for path in sorted(Path("/db").iterdir()):
        if path.is_file() and path.name != "freshclam.dat":
            with path.open("rb") as f:
                files[path.name] = hashlib.file_digest(f, "sha256").hexdigest()
    packages = subprocess.check_output(["dpkg-query", "-W"])
    return digest(json.dumps([inspection_key({}, {}, {}), digest((ROOT/"checks/verify.sh").read_bytes()),
                              digest(packages), files], sort_keys=True).encode())


def group(families: dict, downloads: dict) -> dict:
    grouped = {k: {} for k in downloads}
    for slug, meta in families.items():
        grouped[meta["download"]][slug] = meta
    return grouped


def package_key(entry: dict, families: dict, licenses: dict) -> str:
    terms = {f["license"]: licenses[f["license"]] for f in families.values()}
    return digest(json.dumps([entry, families, terms], sort_keys=True).encode())


def specimens(batch: dict):
    for slug, info in batch.items():
        yield slug + ".png"
        for sample in images(info):
            name = sample["image"]
            if name:
                if not re.fullmatch(f"specimens/{slug}/[a-z0-9-]+[.]png", name):
                    raise ValueError("Unsafe cached specimen name")
                yield name


def save(output: Path, commit: str, downloads: dict, grouped: dict, licenses: dict,
         results: dict, reused: dict) -> None:
    # Store original masks before catalog-wide sizing. Never re-normalize
    # already quantized images or export anything from the input directory.
    with ZipFile(output/"packages.zip", "w") as archive:
        archive.writestr("commit", commit)
        archive.writestr("verifier", verifier())
        for key, families in grouped.items():
            if not families.keys() <= results.keys():
                continue
            batch = {slug: results[slug] for slug in families}
            since = reused[key]["since"] if key in reused else min(i["checked"] for i in batch.values())
            record = dict(inputs=package_key(downloads[key], families, licenses), since=since, results=batch)
            archive.writestr(key+".json", json.dumps(record, allow_nan=False), compress_type=ZIP_DEFLATED)
            for name in specimens(batch):
                archive.write(output/name, name)


def restore(path: Path, output: Path, now: int) -> dict:
    families, downloads, licenses = load()
    denied = set(read(ROOT/"catalog/blocked.json"))
    hits = {}
    with ZipFile(path) as archive:
        if archive.read("verifier").decode() != verifier():
            print("Verifier or signatures changed. Checking all packages.")
            return {}
        for key, selected in group(families, downloads).items():
            entry = downloads[key]
            if blocked(key, entry, denied):
                continue
            try:
                record = json.loads(archive.read(key+".json"))
                batch = record["results"]
                if (record["inputs"] != package_key(entry, selected, licenses)
                        or not 0 < record["since"] <= now < record["since"] + MAX_AGE
                        or batch.keys() != selected.keys()):
                    continue
                for slug, family in selected.items():
                    info = batch[slug]
                    face = entry["members"][family["member"]] if "member" in family else entry["sha256"]
                    if (info["font_hash"] != face or info["status"] != 200
                            or not record["since"] <= info["checked"] <= now
                            or ("notice_sha256" in entry and info["notice"] != entry["notice_sha256"])):
                        raise ValueError("Inconsistent cached evidence")
                for name in specimens(batch):
                    dest = output/name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(archive.read(name))
                hits[key] = record
            except (BadZipFile, ZlibError, KeyError, ValueError, TypeError, AttributeError):
                # Missing or incomplete packages are ordinary cache misses.
                continue
    return hits


if __name__ == "__main__":
    output = ROOT/".work/results"
    try:
        hits = restore(ROOT/".work/packages.zip", output, int(time.time()))
    except (BadZipFile, KeyError, ValueError, OSError) as exc:
        print("Ignoring invalid inspection cache:", type(exc).__name__)
        hits = {}
    (output/"reused.json").write_text(json.dumps(hits))
    (output/"hits.json").write_text(json.dumps(list(hits)))
    print(len(hits), "packages eligible for reuse")
