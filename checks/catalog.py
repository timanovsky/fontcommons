"""Read and validate the catalog without network or font access."""
from __future__ import annotations

from collections.abc import Collection
from datetime import date
import hashlib
import json
import re
import secrets
from pathlib import Path
from urllib.parse import urlsplit, unquote, quote_plus

from jsonschema import Draft202012Validator

from checks.withdrawals import blocked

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
             for path in [ROOT/"catalog/sources.json", ROOT/"catalog/google.json", ROOT/"catalog/writing.json",
                          *sorted((ROOT/"checks").glob("*.py")), ROOT/"checks/clamd.conf",
                          ROOT/"checks/Dockerfile", *sorted((ROOT/"schema").glob("*.json"))]}
    return digest(json.dumps([families, downloads, licenses, rules], sort_keys=True).encode())


def strict(pairs: list[tuple[str, object]]) -> dict:
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate JSON key")
    return dict(pairs)


def read(path: Path) -> dict | list:
    if path.is_symlink() or path.stat().st_size > 512_000:
        raise ValueError(f"Invalid input: {path}")
    return json.loads(path.read_bytes(), object_pairs_hook=strict)


def check_url(url: str, prefix: str, *, exact_files: Collection[str] = ()) -> None:
    parts = urlsplit(url)
    # Only explicitly listed artifacts may contain encoded spaces.
    encoded = url.replace("%20", " ") if url in exact_files else url
    if (not url.startswith(prefix) or parts.scheme != "https" or
            parts.netloc != parts.hostname or parts.fragment or
            not re.fullmatch(r"[a-zA-Z0-9._/~%+,=?-]+", url[8:]) or
            ("?" in url and url != prefix) or
            re.search(r"%(?!5[BbDd]|2[Cc])", encoded) or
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


def google_source(family: dict, entry: dict, source: dict) -> dict:
    """Bind each download and license to the same reviewed Google family."""
    name, license_id = family["name"], family["license"]
    if name in source["manifests"]:
        ref = source["manifests"][name]
        specimen = "https://fonts.google.com/specimen/" + quote_plus(name)
        manifest = "https://fonts.google.com/download/list?family=" + quote_plus(name)
        if (family["source"] != specimen or entry["url"] != ref["url"]
                or entry["notice"] != manifest or "notice_sha256" not in entry
                or license_id != ref["license"] or not re.fullmatch(
                    r"https://fonts[.]gstatic[.]com/s/[a-z0-9_-]+/v[0-9]+/[A-Za-z0-9_-]+[.]ttf", entry["url"])):
            raise ValueError("Unapproved Google download manifest")
        return dict(project=specimen, prefix=entry["url"], notice=manifest, license=license_id)
    area, notice = source["directories"].get(license_id, ("", ""))
    if license_id == "OFL-1.0":
        area, notice = "ofl", "OFL.txt"
    if not area:
        raise ValueError("Unknown Google license")
    project = source["project"] + area + "/"
    folder = family["source"].removeprefix(project)
    if (folder in source["legacy_ofl"]) != (license_id == "OFL-1.0"):
        raise ValueError("Incorrect Google OFL version")
    directory = source["prefix"] + area + "/" + folder + "/"
    if (not re.fullmatch("[a-z0-9_-]+", folder) or not entry["url"].startswith(directory)
            or "/" in entry["url"][len(directory):] or entry["notice"] != directory+notice):
        raise ValueError("Mismatched Google Fonts directory")
    return dict(project=project, prefix=directory, license=license_id)


def review_packages(families: dict, path: Path) -> set[str]:
    """Limit a trusted PR inspection to complete packages, including shared archives."""
    changed = read(path)
    if not isinstance(changed, list) or not changed:
        raise ValueError("Expected changed families for a partial review")
    return {families[key]["download"] for key in changed}


def load(root: Path = ROOT / "catalog") -> tuple[dict, dict, dict]:
    sources = read(ROOT / "catalog/sources.json")
    families = records(root, "families")
    downloads = records(root, "downloads")
    licenses = {v["id"]: v for v in records(ROOT / "catalog", "licenses").values()}
    if len(licenses) != len(list((ROOT / "catalog/licenses").glob("*.json"))):
        raise ValueError("Duplicate license identifier")
    for rule in licenses.values():
        date.fromisoformat(rule["reviewed_on"])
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
        entry = downloads[family["download"]]
        if family["publisher"] == "Google Fonts":
            source = google_source(family, entry, source)
        check_url(family["source"], source["project"])
        if family["license"] != source["license"] or family["license"] not in licenses:
            raise ValueError("Missing or conflicting license")
        check_url(entry["url"], source["prefix"], exact_files=source.get("files", []))
        check_url(entry["notice"], source.get("notice", source["project"] if "notice_phrase" in entry else source["prefix"]))
        if "notice_phrase" in entry and family["publisher"] not in ("C-DAC", "IPA"):
            raise ValueError("Pin notice digest")
        if "notice_phrase" in entry and (entry["notice_phrase"] != source.get("required_phrase")
                or not re.fullmatch("[0-9a-f]{64}", source.get("notice_text_sha256", ""))):
            raise ValueError("Unapproved license evidence")
        if "files" in source and (
                source["files"].get(entry["url"]) != entry["sha256"] or
                entry["notice"] != source["notice"] or
                entry.get("notice_sha256") != source["notice_sha256"] or
                family["source"] != source["project"]):
            raise ValueError("Unapproved source pairing")
        if entry["format"] in ("7z", "tar.gz", "woff") and (
                "files" not in source or not entry["url"].endswith("." + entry["format"])):
            raise ValueError("Unapproved package")
        if entry["format"] == "woff" and family["category"] != "Icons":
            raise ValueError("Only reviewed web icon fonts are supported")
        if entry["format"] in ("zip", "7z", "tar.gz"):
            if family.get("member") not in entry.get("members", {}) or not family["member"].lower().endswith((".ttf",".otf")):
                raise ValueError("Missing archive member")
        elif "member" in family or "members" in entry:
            raise ValueError("Members require an archive")
        identity = (entry["sha256"], family.get("member"))
        if identity in seen:
            raise ValueError(f"Duplicate file {key}")
        seen.add(identity)
        if entry.get("publisher", family["publisher"]) != family["publisher"]:
            raise ValueError("Conflicting download publishers")
        entry["publisher"] = family["publisher"]
    if not families or any("publisher" not in x for x in downloads.values()):
        raise ValueError("Empty index or unreferenced download")
    inventory = read(ROOT / "catalog/google.json")
    date.fromisoformat(inventory["as_of"])
    by_name = {row["name"]: row["id"] for row in inventory["families"]}
    if (len(set(by_name.values())) != len(inventory["families"]) or
            any(families.get(key, {}).get("name") != name for name, key in by_name.items())):
        raise ValueError("Google inventory no longer matches family IDs")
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
        used.update(r["id"] for r in read(ROOT/"catalog/google.json")["families"])
        for prefix in args.new:
            print(mint(prefix, used))
    else:
        print("Families / downloads / licenses:", len(families), len(downloads), len(licenses))
