"""Project the eligible family set into HTML and versioned API views."""
from __future__ import annotations

from checks.writing import named_images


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


def documents(records: list[dict], rules: dict, snapshot: dict) -> dict:
    docs = {}
    for record in records:
        docs["families/"+record["id"]] = snapshot | {"record":record}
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
