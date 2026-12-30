"""Checked-in family snapshots. Only an explicit maintainer command writes these."""
from __future__ import annotations

import json
from pathlib import Path
import re

from checks.catalog import ROOT, id_pattern, read

# Keep the file's own metadata. Runtime observations and live URLs expire separately.
FACTS = ("font_hash", "embedded_name", "style", "version", "copyright", "fsType",
         "size", "axes", "characters", "ranges", "scripts", "languages")


def metadata(record: dict) -> dict:
    return dict(id=record["id"], family=record["family"], terms=record["terms"],
                file={k:v for k,v in record["file"].items() if k != "url"})


def histories(folder: Path) -> dict[str, list[dict]]:
    history: dict[str, list[dict]] = {}
    faces = {}
    for path in sorted(folder.glob("*.json")):
        row = read(path)
        key = row["id"]
        number = row["revision"]
        if (not re.fullmatch(id_pattern("f"), key) or type(number) is not int or
                path.name != f"{key}@{number}.json" or "url" in row["file"]):
            raise ValueError(f"Invalid revision: {path}")
        member = row["family"].get("member")
        expected = row["file"]["members"][member] if member else row["file"]["sha256"]
        if expected != row["info"]["font_hash"]:
            raise ValueError(f"Wrong extracted font digest: {path}")
        face = row["family"]["face_id"]
        if faces.setdefault(face, key) != key:
            raise ValueError("A face cannot be reassigned to another family")
        history.setdefault(key, []).append(row)
    for key, rows in history.items():
        rows.sort(key=lambda r:r["revision"])
        if [r["revision"] for r in rows] != list(range(1,len(rows)+1)):
            raise ValueError(f"Gap in revision history: {key}")
    return history


def pin(record: dict, rows: list[dict], folder: Path) -> None:
    data = metadata(record)
    if rows and metadata(rows[-1]) == data:
        return
    number = len(rows)+1
    doc = dict(schema=1, revision=number, **data,
               info={k:record["info"][k] for k in FACTS})
    path = folder/f"{record['id']}@{number}.json"
    folder.mkdir(parents=True, exist_ok=True)
    with path.open("x") as file:
        json.dump(doc, file, ensure_ascii=False, sort_keys=True, separators=(",",":"))
        file.write("\n")
    print(path.name)


def archived(history: dict, active: set[str]) -> dict:
    docs = {}
    for key, rows in history.items():
        for row in rows:
            docs[f"{key}@{row['revision']}"] = row
            sha = row["info"]["font_hash"]
            if not re.fullmatch(r"[0-9a-f]{64}", sha):
                raise ValueError("Invalid font hash")
            index = docs.setdefault(f"font_sha256/{sha}/entity",dict(schema=1, font_sha256=sha, matches=[]))
            index["matches"].append(row)
        docs[key+"/history"] = dict(schema=1, id=key, current=len(rows) if key in active else None,
                                   revisions=[r["revision"] for r in rows])
        if key not in active:
            docs[key] = dict(schema=1, id=key, status="unavailable")
    return docs


if __name__ == "__main__":
    import argparse
    import time
    from checks.build import assemble
    parser = argparse.ArgumentParser(description="Pin reviewed families from a current verified scan")
    parser.add_argument("ids", nargs="+")
    args = parser.parse_args()
    folder = ROOT/"catalog/revisions"
    history = histories(folder)
    report = json.loads((ROOT/".work/results/report.json").read_text())
    records = {r["id"]:r for r in assemble(report, False, int(time.time()))}
    if not set(args.ids) <= records.keys():
        parser.error("Only successfully verified families can be pinned")
    for key in dict.fromkeys(args.ids):
        pin(records[key], history.get(key, []), folder)
