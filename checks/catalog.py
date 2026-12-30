"""Read and validate the catalog without network or font access."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from pathlib import Path
from urllib.parse import urlsplit, unquote

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]


ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"


def id_pattern(prefix: str) -> str:
    return f"{prefix}-[{ALPHABET}]{{8}}"


def mint(prefix: str, used: set[str]) -> str:
    if prefix not in ("f","a","p","l"):
        raise ValueError("Unknown entity type")
    while True:
        key = prefix+"-"+"".join(secrets.choice(ALPHABET) for _ in range(8))
        if key not in used:
            used.add(key)
            return key


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inspection_key(families: dict, downloads: dict, licenses: dict) -> str:
    # Reapply emergency blocks even to reports made before the withdrawal.
    rules = {str(path.relative_to(ROOT)): digest(path.read_bytes())
             for path in [ROOT/"catalog/sources.json", ROOT/"catalog/writing.json",
                          *sorted((ROOT/"checks").glob("*.py")), ROOT/"checks/clamd.conf",
                          ROOT/"checks/Dockerfile", *sorted((ROOT/"schema").glob("*.json"))]}
    return digest(json.dumps([families, downloads, licenses, rules], sort_keys=True).encode())


def blocked(key: str, item: dict, denied: set[str]) -> bool:
    # Every link to a ZIP delivers all its members.
    return bool(denied.intersection([key, item["sha256"], item["url"], item["notice"],
                                     *item.get("members", {}).values()]))


def strict(pairs: list[tuple[str, object]]) -> dict:
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate JSON key")
    return dict(pairs)


def read(path: Path) -> dict | list:
    if path.is_symlink() or path.stat().st_size > 512_000:
        raise ValueError(f"Invalid input: {path}")
    return json.loads(path.read_bytes(), object_pairs_hook=strict)


def check_url(url: str, prefix: str) -> None:
    parts = urlsplit(url)
    if (not url.startswith(prefix) or parts.scheme != "https" or
            parts.netloc != parts.hostname or parts.fragment or
            not re.fullmatch(r"[a-zA-Z0-9._/~%+,=?-]+", url[8:]) or
            ("?" in url and url != prefix) or
            re.search(r"%(?!5[BbDd]|2[Cc])", url) or
            any(segment in (".", "..") for segment in unquote(parts.path).split("/"))):
        raise ValueError(f"Outside reviewed source: {url}")


def records(root: Path, folder: str) -> dict:
    validator = Draft202012Validator(read(ROOT / "schema" / (folder + ".json")))
    data = {}
    parent = root / folder
    if parent.is_symlink():
        raise ValueError("symlink")
    for path in sorted(parent.iterdir()):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}\.json", path.name):
            raise ValueError(f"Bad record filename {path}")
        prefix = {"families":"f","downloads":"p"}.get(folder)
        if prefix and not re.fullmatch(id_pattern(prefix), path.stem):
            raise ValueError(f"Invalid {folder} ID: {path.stem}")
        record = read(path)
        validator.validate(record)
        data[path.stem] = record
    return data


def load(root: Path = ROOT / "catalog") -> tuple[dict, dict, dict]:
    sources = read(ROOT / "catalog/sources.json")
    families = records(root, "families")
    downloads = records(root, "downloads")
    licenses = {v["id"]: v for v in records(ROOT / "catalog", "licenses").values()}
    if len(licenses) != len(list((ROOT / "catalog/licenses").glob("*.json"))):
        raise ValueError("Duplicate license identifier")
    for rule in licenses.values():
        if urlsplit(rule["terms"]).scheme != "https" or not urlsplit(rule["terms"]).hostname:
            raise ValueError("Missing license terms")
    if len({r["catalog_id"] for r in licenses.values()}) != len(licenses):
        raise ValueError("Duplicate license ID")
    if len({f["face_id"] for f in families.values()}) != len(families):
        raise ValueError("Duplicate face ID")
    seen, labels = set(), set()
    for key, family in families.items():
        family.setdefault("credit", "")
        label = family["name"].casefold()
        if label in labels:
            raise ValueError(f"Duplicate name {label}")
        labels.add(label)
        source = sources[family["publisher"]]
        check_url(family["source"], source["project"])
        if family["license"] != source["license"] or family["license"] not in licenses:
            raise ValueError("Missing or conflicting license")
        entry = downloads[family["download"]]
        check_url(entry["url"], source["prefix"])
        check_url(entry["notice"], source.get("notice", source["project"] if "notice_phrase" in entry else source["prefix"]))
        if "notice_phrase" in entry and family["publisher"] not in ("C-DAC", "IPA"):
            raise ValueError("Pin notice digest")
        if "notice_phrase" in entry and entry["notice_phrase"] != source.get("required_phrase"):
            raise ValueError("Unapproved license evidence")
        if family["publisher"] == "Google Fonts":
            folder = family["source"].removeprefix(source["project"])
            directory = source["prefix"] + folder + "/"
            if (not re.fullmatch("[a-z0-9_-]+", folder) or not entry["url"].startswith(directory)
                    or "/" in entry["url"][len(directory):] or entry["notice"] != directory+"OFL.txt"):
                raise ValueError("Mismatched Google Fonts directory")
        if entry["format"] == "zip":
            if family.get("member") not in entry["members"] or not family["member"].lower().endswith((".ttf",".otf")):
                raise ValueError("Missing ZIP member")
        elif "member" in family or "members" in entry:
            raise ValueError("Members require a ZIP")
        identity = (entry["sha256"], family.get("member"))
        if identity in seen:
            raise ValueError(f"Duplicate file {key}")
        seen.add(identity)
        if entry.get("publisher", family["publisher"]) != family["publisher"]:
            raise ValueError("Conflicting download publishers")
        entry["publisher"] = family["publisher"]
    if not families or any("publisher" not in x for x in downloads.values()):
        raise ValueError("Empty index or unreferenced download")
    return families, downloads, licenses


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--new", choices=("f","a","p","l"), nargs="+")
    args = parser.parse_args()
    families, downloads, licenses = load()
    if args.new:
        used = set(families) | set(downloads) | {r["face_id"] for r in families.values()}
        used.update(r["catalog_id"] for r in licenses.values())
        for path in (ROOT/"catalog/revisions").glob("*.json"):
            row = read(path)
            used.update([row["id"], row["family"]["face_id"], row["family"]["download"], row["terms"]["catalog_id"]])
        for prefix in args.new:
            print(mint(prefix, used))
    else:
        print("Families / downloads / licenses:", len(families), len(downloads), len(licenses))
