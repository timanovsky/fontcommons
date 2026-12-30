"""Project the eligible family set into HTML and versioned API views."""
from __future__ import annotations

from checks.writing import named_images
from checks.catalog import ROOT, read


def indexes(records: list[dict], rules: dict) -> dict:
    result = {"scripts": {}, "languages": {}}
    for kind, field in (("scripts", "writing"), ("languages", "orthographies")):
        definitions = rules[kind].copy()
        if kind == "scripts":
            for record in records:
                for code in record["info"][field]:
                    if code not in definitions:
                        from fontTools.unicodedata import script_name
                        definitions[code] = dict(name=script_name(code), tag="und", standard="", letters="", numerals="")
        for key, definition in definitions.items():
            entries = []
            for record in records:
                evidence = record["info"][field].get(key)
                if evidence:
                    entries.append(dict(id=record["id"], open=record["terms"]["open"], **evidence))
            if not entries:
                continue
            def primary(entry: dict) -> dict:
                return entry["samples"]["standard"] if kind == "scripts" else entry["sample"]
            verified = [e for e in entries if primary(e)["image"]]
            exemplar = next((primary(e)["image"] for e in verified if e["open"]), None)
            result[kind][key] = dict(key=key, **definition, count=len(entries), verified=len(verified),
                                     exemplar=exemplar, families=entries)
    return result


def google_coverage(records: list[dict]) -> dict:
    """Track a complete upstream snapshot separately from live download eligibility."""
    inventory = read(ROOT / "catalog/google.json")
    live = {r["id"]: r for r in records}
    rows = []
    for item in inventory["families"]:
        row = live.get(item["id"])
        active = row and row["family"]["name"] == item["name"]
        status = row.get("availability", "verified") if active else "withheld"
        rows.append(dict(id=item["id"], name=item["name"], status=status,
                         reason=None if active else item.get("reason", "No current verification")))
    return dict(as_of=inventory["as_of"], families=rows)


def documents(records: list[dict], rules: dict, snapshot: dict) -> dict:
    # Compact discovery for clients that do not need full Unicode ranges or samples.
    docs = {"index": snapshot | {"families": [
        dict(id=r["id"], revision=r["revision"], name=r["family"]["name"],
             aliases=r["family"].get("aliases", []), category=r["family"]["category"],
             style=r["info"]["style"], license=r["terms"]["id"], open=r["terms"]["open"],
             metadata=r["id"]+".json", availability=r["availability"], last_verified=r["info"]["checked"],
             script_samples=sorted(k for k,v in r["info"]["writing"].items() if v["samples"]["standard"]["image"]),
             language_samples=sorted(k for k,v in r["info"]["orthographies"].items() if v["sample"]["image"]))
        for r in sorted(records, key=lambda row:row["family"]["name"].casefold())
    ]}}
    docs["google-fonts"] = snapshot | google_coverage(records)
    for record in records:
        docs[record["id"]] = snapshot | {"record":record}
    for collection, public in (("catalog", True), ("restricted", False)):
        docs[collection] = snapshot | {"families":[r for r in records if r["terms"]["open"] is public]}
    for kind, groups in indexes(records, rules).items():
        docs[kind] = snapshot | {kind:[]}
        for key, group in groups.items():
            docs[kind][kind].append({k:v for k,v in group.items() if k != "families"})
            docs[kind+"/"+key.lower()] = snapshot | {kind[:-1]: group}
    docs["licenses"] = snapshot | {"licenses":{r["terms"]["id"]:r["terms"] for r in records}}
    docs["specimens"] = snapshot | {"specimens":[
        dict(id=r["id"], open=r["terms"]["open"], font_hash=r["info"]["font_hash"],
             kind=kind, key=key, mode=mode, text=sample["text"], image=sample["image"])
        for r in records for kind, key, mode, sample in named_images(r["info"]) if sample["image"]]}
    return docs
