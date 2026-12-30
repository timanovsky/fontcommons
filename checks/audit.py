"""Audit the complete checked-in release before downloading or parsing fonts."""
from collections import Counter
import json
from pathlib import Path

from checks.catalog import ROOT, load
from checks.revisions import histories, metadata


def validate_snapshot(row: dict) -> None:
    family, info = row["family"], row["info"]
    key = row["id"]
    file = row["file"]
    if "notice_sha256" in file:
        for name, sha in file.get("members", {}).items():
            if (Path(name).name.lower() in {"license", "license.txt", "license.md"} and
                    sha != file["notice_sha256"]):
                raise ValueError(f"{key}: packaged {name} differs from the pinned notice")
    ranges = info["ranges"]
    end, count = -1, 0
    for low, high in ranges:
        if not end < low <= high <= 0x10FFFF:
            raise ValueError(f"{key}: invalid or overlapping coverage ranges")
        end = high
        count += high - low + 1
    if not count or count != info["characters"]:
        raise ValueError(f"{key}: character count differs from coverage")
    points = {ord(c) for c in family["specimen"] if c != " "}
    if not points or any(not any(a <= c <= b for a, b in ranges) for c in points):
        raise ValueError(f"{key}: specimen outside mapped coverage")
    if family["category"] == "Icons" and (info["scripts"] or info["languages"]):
        raise ValueError(f"{key}: pictograms are not language evidence")
    if not family.get("member") and info["size"] != row["file"]["bytes"]:
        raise ValueError(f"{key}: file size mismatch")
    for axis, (low, default, high) in info["axes"].items():
        if not low <= default <= high:
            raise ValueError(f"{key}: invalid default for {axis}")


def audit(root: Path = ROOT / "catalog") -> dict:
    families, files, licenses = load(root)
    history = histories(root / "revisions")
    hashes, formats, license_counts = {}, Counter(), Counter()
    for key, family in families.items():
        file = files[family["download"]]
        current = dict(id=key, family=family, file=file, terms=licenses[family["license"]])
        if not history.get(key) or metadata(history[key][-1]) != metadata(current):
            raise ValueError(f"{key}: missing or stale revision")
        latest = history[key][-1]
        validate_snapshot(latest)
        sha = latest["info"]["font_hash"]
        if sha in hashes:
            raise ValueError(f"{key} and {hashes[sha]}: duplicate active font bytes")
        hashes[sha] = key
        formats[file["format"]] += 1
        license_counts[family["license"]] += 1
    return dict(families=len(families), downloads=len(files),
                download_bytes=sum(f["bytes"] for f in files.values()),
                families_by_format=formats, families_by_license=license_counts)


if __name__ == "__main__":
    print(json.dumps(audit(), sort_keys=True, indent=2))
