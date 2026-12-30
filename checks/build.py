"""Build a portable static snapshot from the current inspection report."""
from __future__ import annotations

import argparse
import csv
import hashlib
from html import escape
import os
import json
import shutil
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from checks.browse import PAGE_SIZE, browser_assets
from checks.availability import evidence, previous, retained
from checks.revisions import archived, histories, metadata
from checks.contracts import contracts
from checks.writing import images, is_text_face, registry
from checks.indexes import indexes, documents, google_coverage
from checks.catalog import ROOT, blocked, inspection_key, load, read

REPO = "https://github.com/timanovsky/fontcommons"
DAY = 86400
PROJECT_URL = "https://timanovsky.github.io/fontcommons/"
USE_LABELS = {"Server": "Private server rendering", "Commercial": "Commercial design work",
              "Web hosting": "Webfont hosting"}


def site_url() -> str:
    base = (os.getenv("SITE_URL") or PROJECT_URL).rstrip("/") + "/"
    if base not in (PROJECT_URL, "https://fontcommons.org/", "https://www.fontcommons.org/"):
        raise ValueError("Unexpected Pages URL")
    return base


def report_email() -> str:
    address = os.getenv("REPORT_EMAIL", "")
    if address and not re.fullmatch(r"[a-zA-Z0-9._+-]+@[a-zA-Z0-9.-]+[.][a-zA-Z]{2,}", address):
        raise ValueError("Invalid public reporting address")
    return address


def markdown_text(value: str) -> str:
    # Metadata belongs on a single line and cannot introduce new Markdown links.
    return re.sub(r"([\\\[\]`*_~|()])", r"\\\1", escape(" ".join(value.split()), quote=False))


def stamp(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%d %b %Y · %H:%M UTC")


def export(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))+"\n")


def safe_cell(value: str) -> str:
    return "'"+value if value.lstrip().startswith(("=", "-", "+", "@")) else value


def scan_expiry(report: dict) -> int:
    # A new snapshot cannot extend the lifetime of a reused inspection.
    oldest = report.get("oldest_reused")
    return (report["at"] if oldest is None else min(oldest, report["at"])) + 2*DAY


def assemble(report: dict, preview: bool, now: int) -> list[dict]:
    families, downloads, licenses = load()
    if report["preview"] != preview:
        raise ValueError("Preview and verified reports are not interchangeable")
    if report["records"] != inspection_key(families, downloads, licenses):
        raise ValueError("Metadata changed since inspection")
    if not preview and (not report["at"] <= now < scan_expiry(report) or not report["engine"].startswith("ClamAV ")):
        raise ValueError("Missing current scan")
    denied = set(read(ROOT/"catalog/blocked.json"))
    records = []
    featured = read(ROOT / "catalog/featured.json")
    for key, info in report["results"].items():
        family = families[key]
        entry = downloads[family["download"]]
        if blocked(family["download"], entry, denied):
            continue
        if not preview and not 0 <= now-info["checked"] < 7*DAY:
            continue
        expected = entry["members"][family["member"]] if "member" in family else entry["sha256"]
        if expected != info["font_hash"]:
            raise ValueError("Inspection hash mismatch")
        rank = featured.index(key) if key in featured else len(featured)
        records.append(dict(id=key, family=family, file=entry, terms=licenses[family["license"]],
                            info=info, rank=rank, availability="verified"))
    return sorted(records, key=lambda x: (x["rank"],x["family"]["name"].casefold()))


def retain_outages(records: list[dict], report: dict, history: dict, rules: dict) -> dict[str, Path]:
    """Keep previously inspected faces during transport failures only."""
    base = ROOT / ".work"
    old = previous(base / "previous")
    state = {row["id"]: evidence(row) for row in records}
    sources = {}
    offline = set(report.get("unavailable", []))
    if offline:
        families, downloads, licenses = load()
        denied = set(read(ROOT / "catalog/blocked.json"))
        featured = read(ROOT / "catalog/featured.json")
        for key, family in families.items():
            package = family["download"]
            if package not in offline or key in state or key not in old or key not in history:
                continue
            file = downloads[package]
            if blocked(package, file, denied):
                continue
            prior = old[key]
            status = retained(family, file, prior, report["at"])
            if not status:
                continue
            state[key] = prior
            if status == "expired":
                continue
            info = dict(history[key][-1]["info"], writing={}, orthographies={}, languages={})
            info.update({k:v for k,v in prior.items() if k != "identity"})
            text_face = is_text_face(family, rules)
            if not text_face:
                info["scripts"] = []
            # Use the original verified images, never render uninspected bytes.
            for folder in ("site", "legacy"):
                site = base/"previous"/folder
                path = site/"v1"/(key+".json")
                if not path.exists():
                    continue
                doc = read(path)
                last = doc.get("record")
                if (doc.get("preview", True) or not last or last["id"] != key or
                        evidence(last) != prior or last["family"]["specimen"] != family["specimen"] or
                        not (site/"assets"/(key+".png")).is_file()):
                    continue
                sources[key] = site
                if not text_face:
                    break  # Keep the family preview, discard legacy text evidence.
                prior_info = last["info"]
                for code, script in prior_info["writing"].items():
                    definition = rules["scripts"].get(code, {})
                    if all(script["samples"][m]["text"] == definition.get(m, "")
                           for m in ("standard", "letters", "numerals")):
                        info["writing"][code] = script
                definitions = rules if doc["registry_version"] == rules["version"] else {}
                if (site/"writing.json").exists():
                    definitions = read(site/"writing.json")
                    if definitions["version"] != doc["registry_version"]:
                        definitions = {}
                for code, sample in prior_info["orthographies"].items():
                    language = rules["languages"].get(code)
                    if (language and definitions.get("languages", {}).get(code) == language and
                            (not sample["review"] or sample["review"] in rules["reviews"])):
                        info["orthographies"][code] = sample
                        if sample["sample"]["image"]:
                            info["languages"][language["name"]] = language["text"]
                break
            rank = featured.index(key) if key in featured else len(featured)
            records.append(dict(id=key, family=family, file=file, terms=licenses[family["license"]],
                                info=info, rank=rank, availability=status))
        records.sort(key=lambda row: (row["rank"], row["family"]["name"].casefold()))
    export(base/"next"/"last-verified.json",
           dict(commit=report["commit"], generated=report["at"], families=state))
    return sources


def main(preview: bool = False) -> None:
    now = int(time.time())
    result = ROOT / ".work/results"
    report = json.loads((result / "report.json").read_text())
    records = assemble(report, preview, now)
    history = histories(ROOT/"catalog/revisions")
    rules = registry()
    cached = {} if preview else retain_outages(records, report, history, rules)
    for row in records:
        versions = history.get(row["id"], [])
        if not versions or metadata(versions[-1]) != metadata(row):
            if not preview:
                raise ValueError(f"Pin the reviewed metadata with python -m checks.revisions {row['id']}")
            row["revision"] = None
        else:
            row["revision"] = len(versions)
    # A historical observation must never expire an otherwise fresh snapshot.
    expiry = min([scan_expiry(report)] + [
        r["info"]["checked"] + 7*DAY for r in records if not preview and r["availability"] == "verified"
    ])
    views = indexes(records, rules)
    snapshot = dict(registry_version=rules["version"], schema=1, generated=report["at"], expires=expiry, engine=report["engine"],
                    shaping=report["shaping"], policy=report["records"],
                    samples={v["name"]:[v["tag"],v["text"]] for v in rules["languages"].values()}, commit=report["commit"], preview=preview)
    out = ROOT / ("preview" if preview else "dist")
    if out.is_symlink():
        raise ValueError("Unsafe output path")
    if out.exists():
        for old in out.iterdir():
            if old.is_symlink() or old.is_file():
                old.unlink()
            else:
                shutil.rmtree(old)
    (out/"assets").mkdir(parents=True)
    (out/".nojekyll").touch()
    shutil.copyfile(ROOT/"site/icon.svg", out/"assets/icon.svg")
    assets, scripts = browser_assets(out/"assets", ROOT/"site", records, views, cached, rules)
    env = Environment(loader=FileSystemLoader(ROOT/"site"), autoescape=select_autoescape(),
                      undefined=StrictUndefined, trim_blocks=True,lstrip_blocks=True)
    env.policies["json.dumps_kwargs"] = dict(sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    env.filters["markdown_text"] = markdown_text
    env.filters["stamp"] = stamp
    env.filters["bytesize"] = lambda n: f"{n/1048576:.1f} MB" if n>=1048576 else f"{n/1024:.0f} KB"
    env.filters["quote"] = lambda value: quote(value,safe="")
    licenses = {r["terms"]["id"]:r["terms"] for r in records}
    groups = {"Category":sorted({r["family"]["category"] for r in records}),
              "Language":sorted({lang for r in records for lang in r["info"]["languages"]}),
              "Script":scripts,
              "License":sorted({r["terms"]["short"] for r in records}),
              "Publisher":sorted({r["family"]["publisher"] for r in records}),
              "Use":list(next(iter(licenses.values()))["uses"]) if licenses else [],
              "Format":sorted({r["file"]["format"].upper() for r in records})}
    base = site_url()
    repo = REPO if os.getenv("PUBLIC_REPO") == "true" else ""
    env.globals.update(assets=assets, page_size=PAGE_SIZE, report_email=report_email(), use_labels=USE_LABELS,
                       cached_specimens=set(cached), is_text_face=is_text_face)
    by_id = {r["id"]:r for r in records}
    def page(destination: str, template: str, title: str, **values: object) -> None:
        target = out/destination
        target.parent.mkdir(parents=True,exist_ok=True)
        resource = None
        if template in ("index", "licenses"):
            resource = template
        elif template in ("family", "revision"):
            resource = destination.split("/")[0]
        elif template == "directory":
            resource = values["kind"]
        elif template == "compare":
            resource = destination.rsplit("/", 1)[0]
        elif template == "lookup":
            resource = destination.removeprefix("v1/").removesuffix("index.html")+"entity"
        text = env.get_template(template+".html").render(
            resource=resource, canonical=base+destination.removesuffix("index.html"),
            root=urlsplit(base).path if template == "missing" else "../"*destination.count("/"), repo=repo, title=title, active=template,
            fonts=records, groups=groups, licenses=licenses, meta=snapshot, views=views,
            by_id=by_id, rules=rules, history=history, **values)
        target.write_text(text)
    pages = max(1, (len(records)+PAGE_SIZE-1)//PAGE_SIZE)
    for number in range(1, pages+1):
        offset = (number-1)*PAGE_SIZE
        page("index.html" if number == 1 else f"browse-{number}.html", "index",
             "FontCommons — Free fonts, clear licenses" if number == 1 else f"Browse fonts · Page {number} · FontCommons",
             offset=offset, number=number, pages=pages)
    page("licenses/index.html","licenses","License guide · FontCommons")
    page("about/index.html","about","About · FontCommons", google=google_coverage(records))
    page("404.html","missing","Page unavailable · FontCommons")
    prefix = out/"v1"
    for kind, items in views.items():
        page(f"{kind}/index.html", "directory", kind.title()+" · FontCommons", kind=kind)
        for key, group in items.items():
            modes = ("standard", "letters", "numerals") if kind == "scripts" else ("standard",)
            for mode in modes:
                filename = "index" if mode == "standard" else mode
                page(f"{kind}/{key.lower()}/{filename}.html", "compare",
                     group["name"]+" · FontCommons", kind=kind, group=group, mode=mode)
    for row in records:
        key = row["id"]
        for sample in images(row["info"]):
            path = sample["image"]
            if path:
                if not re.fullmatch("specimens/"+key+"/[a-z0-9-]+[.]png", path):
                    raise ValueError("Invalid specimen path")
                source = cached[key]/"v1"/path if key in cached else result/path
                if source.resolve() != source or not source.is_file():
                    raise ValueError("Missing or unsafe specimen")
                (prefix/path).parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(source, prefix/path)
        if key in cached or row["availability"] == "verified":
            specimens = cached[key]/"assets" if key in cached else result
            source = specimens/(key+".png")
            if source.resolve() != source or not source.is_file():
                raise ValueError("Missing or unsafe family specimen")
            shutil.copyfile(source, out/"assets"/(key+".png"))
        page(f"{key}/index.html","family",row["family"]["name"]+" · FontCommons", r=row)
    for key, versions in history.items():
        for version in versions:
            page(f"{key}@{version['revision']}/index.html","revision",
                 version["family"]["name"]+" · Revision "+str(version["revision"]), r=version)
    archive = archived(history, set(by_id))
    for resource, data in archive.items():
        if resource.startswith("font_sha256/"):
            page(f"v1/font_sha256/{data['font_sha256']}/index.html", "lookup",
                 "Font fingerprint · FontCommons", lookup=data)
    if not preview:
        for name, schema in contracts().items():
            export(prefix/"schemas"/(name+".json"), schema)
        docs = documents(records, rules, snapshot) | archive
        guide = env.get_template("llms.txt").render(base=base, meta=snapshot,
                                                    families=docs["index"]["families"], by_id=by_id)
        (out/"llms.txt").write_text(guide.rstrip()+"\n")
        (out/"robots.txt").write_text(f"Sitemap: {base}sitemap.txt\n")
        for name, data in docs.items():
            export(prefix/(name+".json"), data)
        for classification, public in [("catalog",True),("restricted",False)]:
            subset = [r for r in records if r["terms"]["open"] is public]
            with (prefix/(classification+".csv")).open("w",newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["id","revision","face_id","package_id","license_id","name","style","license","publisher","source","notice","url","archive_member","download_sha256","font_sha256","checked_utc","expires_utc","scripts","shaped_samples","registry_version","license_assessment","license_reviewed_on","availability"])
                for r in subset:
                    fam, item, info = r["family"],r["file"],r["info"]
                    writer.writerow(map(safe_cell,[r["id"],str(r["revision"]),fam["face_id"],fam["download"],r["terms"]["catalog_id"],fam["name"],info["style"],fam["license"],
                        fam["publisher"],fam["source"],item["notice"],item["url"],fam.get("member",""),
                        item["sha256"],info["font_hash"],stamp(info["checked"]),stamp(expiry),
                        "|".join(info["writing"]), "|".join(k for k,v in info["orthographies"].items()
                                                          if v["sample"]["image"]), str(rules["version"]),
                        r["terms"]["assessment"],r["terms"]["reviewed_on"],r["availability"]]))
        paths = sorted(p for p in prefix.rglob("*") if p.is_file())
        (prefix/"SHA256SUMS").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(prefix)}\n" for p in paths))
    (out/"sitemap.txt").write_text("".join(base+str(p.relative_to(out)).removesuffix("index.html")+"\n"
        for p in sorted(p for p in out.rglob("*.html") if p.name != "404.html")))
    print(f"{out.name}: {len(records)} families")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview",action="store_true")
    main(parser.parse_args().preview)
