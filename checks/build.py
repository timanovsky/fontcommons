"""Build a portable static snapshot from the current inspection report."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from checks.catalog import ROOT, blocked, inspection_key, load, read

REPO = "https://github.com/timanovsky/fontcommons"
DAY = 86400


def stamp(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%d %b %Y · %H:%M UTC")


def export(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))+"\n")


def safe_cell(value: str) -> str:
    return "'"+value if value.lstrip().startswith(("=", "-", "+", "@")) else value


def assemble(report: dict, preview: bool, now: int) -> list[dict]:
    families, downloads, licenses = load()
    if report["preview"] != preview:
        raise ValueError("Preview and verified reports are not interchangeable")
    if report["records"] != inspection_key(families, downloads, licenses):
        raise ValueError("Metadata changed since inspection")
    if not preview and (not 0 <= now-report["at"] < 2*DAY or not report["engine"].startswith("ClamAV ")):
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
                            info=info, rank=rank))
    return sorted(records, key=lambda x: (x["rank"],x["family"]["name"].casefold()))


def main(preview: bool = False) -> None:
    now = int(time.time())
    result = ROOT / ".work/results"
    report = json.loads((result / "report.json").read_text())
    records = assemble(report, preview, now)
    expiry = min([report["at"]+2*DAY]+[r["info"]["checked"]+7*DAY for r in records if not preview])
    snapshot = dict(schema=1, generated=report["at"], expires=expiry, engine=report["engine"],
                    shaping=report["shaping"], policy=report["records"],
                    samples=read(ROOT/"catalog/languages.json"), commit=report["commit"], preview=preview)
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
    for name in ["main.css","app.js","icon.svg"]:
        shutil.copyfile(ROOT/"site"/name, out/"assets"/name)
    env = Environment(loader=FileSystemLoader(ROOT/"site"), autoescape=select_autoescape(),
                      undefined=StrictUndefined, trim_blocks=True,lstrip_blocks=True)
    env.filters["stamp"] = stamp
    env.filters["bytesize"] = lambda n: f"{n/1048576:.1f} MB" if n>=1048576 else f"{n/1024:.0f} KB"
    env.filters["quote"] = lambda value: quote(value,safe="")
    licenses = {r["terms"]["id"]:r["terms"] for r in records}
    groups = {"Category":sorted({r["family"]["category"] for r in records}),
              "Language":sorted({lang for r in records for lang in r["info"]["languages"]}),
              "Script":sorted({s for r in records for s in r["info"]["scripts"]}),
              "License":sorted({r["terms"]["short"] for r in records}),
              "Publisher":sorted({r["family"]["publisher"] for r in records}),
              "Use":list(next(iter(licenses.values()))["uses"]) if licenses else [],
              "Format":sorted({r["file"]["format"].upper() for r in records})}
    def page(destination: str, template: str, title: str, **values: object) -> None:
        target = out/destination
        target.parent.mkdir(parents=True,exist_ok=True)
        text = env.get_template(template+".html").render(
            root="/fontcommons/" if template == "missing" else "../"*destination.count("/"), repo=REPO, title=title, active=template,
            fonts=records, groups=groups, licenses=licenses, meta=snapshot, **values)
        target.write_text(text)
    page("index.html","index","FontCommons — Free fonts, clear licenses")
    page("licenses/index.html","licenses","License guide · FontCommons")
    page("about/index.html","about","About · FontCommons")
    page("404.html","missing","Page unavailable · FontCommons")
    for row in records:
        key = row["id"]
        shutil.copyfile(result/(key+".png"), out/"assets"/(key+".png"))
        page(f"fonts/{key}/index.html","family",row["family"]["name"]+" · FontCommons", r=row)
    if not preview:
        prefix = out/"v1"
        prefix.mkdir()
        for record in records:
            export(prefix/"families"/(record["id"]+".json"),snapshot|{"record":record})
        for classification, public in [("catalog",True),("restricted",False)]:
            subset = [r for r in records if r["terms"]["open"] is public]
            export(prefix/(classification+".json"),snapshot|{"families":subset})
            with (prefix/(classification+".csv")).open("w",newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["id","name","style","license","publisher","source","notice","url","archive_member","download_sha256","font_sha256","checked_utc","expires_utc"])
                for r in subset:
                    fam, item, info = r["family"],r["file"],r["info"]
                    writer.writerow(map(safe_cell,[r["id"],fam["name"],info["style"],fam["license"],
                        fam["publisher"],fam["source"],item["notice"],item["url"],fam.get("member",""),
                        item["sha256"],info["font_hash"],stamp(info["checked"]),stamp(expiry)]))
        paths = sorted(p for p in prefix.rglob("*") if p.is_file())
        (prefix/"SHA256SUMS").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(prefix)}\n" for p in paths))
    base = "https://timanovsky.github.io/fontcommons/"
    (out/"sitemap.txt").write_text("".join(base+str(p.relative_to(out)).removesuffix("index.html")+"\n"
        for p in sorted(out.rglob("index.html"))))
    print(f"{out.name}: {len(records)} families")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview",action="store_true")
    main(parser.parse_args().preview)
