"""Small static browser assets. The public v1 documents stay independent."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

from checks.writing import is_text_face

PAGE_SIZE = 60


def asset(output: Path, name: str, body: bytes) -> str:
    stem, ext = name.rsplit(".", 1)
    filename = f"{stem}.{sha256(body).hexdigest()[:16]}.{ext}"
    (output / filename).write_bytes(body)
    return "assets/" + filename


def deltas(ranges: list) -> list[int]:
    encoded = []
    start = 0
    for first, last in ranges:
        if not start <= first <= last <= 0x10ffff:
            raise ValueError("Invalid character intervals")
        encoded.extend((first-start, last-first))
        start = last + 1
    return encoded


def listing(row: dict, rank: int, views: dict, cached: dict, rules: dict) -> dict:
    family, info, terms = row["family"], row["info"], row["terms"]
    variants = {}
    for code, entry in info["writing"].items():
        samples = entry["samples"]
        group = views["scripts"][code]
        # Only scripts without a standard text need mapped-letter previews here.
        sample = samples["standard"] if group["standard"] else samples.get("partial")
        if sample and sample["image"]:
            variants[group["name"]] = [sample["image"], sample["text"]]
    scripts = list(variants)
    for key, entry in info["orthographies"].items():
        sample = entry["sample"]
        if sample["image"]:
            variants["lang-"+views["languages"][key]["name"]] = [sample["image"], sample["text"]]
    return dict(
        key=row["id"], rank=rank, name=family["name"], category=family["category"],
        publisher=family["publisher"], style="Variable" if info["axes"] else info["style"],
        variable=bool(info["axes"]), size=row["file"]["bytes"], chars=info["characters"],
        format=row["file"]["format"].upper(), license=terms["short"], terms=terms["id"],
        collection="open" if terms["open"] else "restricted", script=scripts,
        textFace=is_text_face(family, rules), language=list(info["languages"]), variants=variants,
        specimen=family["specimen"] if row["availability"] == "verified" or row["id"] in cached else None,
        availability=row["availability"], checked=info["checked"] if row["availability"] != "verified" else None,
        keywords=" ".join([info["font_hash"], family["face_id"], family["download"],
                           f"{row['id']}@{row['revision']}", family["designer"],
                           *family.get("aliases", []), family["specimen"]]))


def browser_assets(output: Path, site: Path, records: list, views: dict,
                   cached: dict, rules: dict) -> tuple[dict, list[str]]:
    def script(name, variable, data):
        text = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        return asset(output, name, f"window.{variable}={text};\n".encode())

    rows = [listing(r, i, views, cached, rules) for i, r in enumerate(records)]
    coverage = {r["id"]: deltas(r["info"]["ranges"]) for r in records}
    assets = dict(app=asset(output, "app.js", (site/"app.js").read_bytes()),
                  css=asset(output, "main.css", (site/"main.css").read_bytes()),
                  index=script("browse.js", "fontRows", rows),
                  coverage=script("coverage.js", "fontCoverage", coverage))
    return assets, sorted({s for row in rows for s in row["script"]})
