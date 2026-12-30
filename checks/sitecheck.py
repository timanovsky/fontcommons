"""Verify local navigation, download eligibility and static output boundaries."""
import json
import re
from jsonschema import Draft202012Validator

from checks.contracts import contracts, contract_name
from checks.indexes import documents
from checks.writing import images, registry
from checks.catalog import digest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from checks.catalog import ROOT
from checks.build import site_url, REPO
import os
from checks.revisions import archived, histories


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ("src", "href") and value:
                self.links.append((key, value))


def validate_exports(root: Path, history: dict) -> None:
    validators = {}
    schemas = contracts()
    for name, spec in schemas.items():
        Draft202012Validator.check_schema(spec)
        validators[name] = Draft202012Validator(spec)
    paths = sorted(p for p in root.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    manifest = "".join(f"{digest(p.read_bytes())}  {p.relative_to(root)}\n" for p in paths)
    if (root/"SHA256SUMS").read_text() != manifest:
        raise ValueError("Checksum manifest mismatch")
    base = json.loads((root/"catalog.json").read_text())
    rows = base.pop("families") + json.loads((root/"restricted.json").read_text())["families"]
    rows.sort(key=lambda x: (x["rank"], x["family"]["name"].casefold()))
    rules = registry()
    if base["registry_version"] != rules["version"]:
        raise ValueError("Wrong registry version")
    docs = documents(rows, rules, base) | archived(history, {row["id"] for row in rows})
    expected = {f"schemas/{k}.json" for k in schemas} | {k+".json" for k in docs}
    expected.update(("catalog.csv","restricted.csv"))
    expected.update(k.removesuffix("entity")+"index.html" for k in docs if k.startswith("font_sha256/"))
    for row in rows:
        for sample in images(row["info"]):
            if sample["image"]:
                expected.add(sample["image"])
    if expected != {p.relative_to(root).as_posix() for p in paths}:
        raise ValueError("Unexpected or missing export files")
    for name, spec in schemas.items():
        if json.loads((root/"schemas"/(name+".json")).read_text()) != spec:
            raise ValueError("Schema drift")
    for key, doc in docs.items():
        data = json.loads((root/(key+".json")).read_text())
        validators[contract_name(key)].validate(data)
        if data != doc:
            raise ValueError("Index differs from catalog: "+key)


def validate(folder: Path, revision_folder: Path = ROOT/"catalog/revisions") -> None:
    preview = folder.name == "preview"
    base = site_url()
    prefix = urlsplit(base).path
    sitemap = [base+p.relative_to(folder).as_posix().removesuffix("index.html")
               for p in sorted(folder.rglob("*.html")) if p.name != "404.html"]
    if (folder/"sitemap.txt").read_text().splitlines() != sitemap:
        raise ValueError("Sitemap and deployed URL differ")
    total = 0
    for path in folder.rglob("*"):
        if path.is_dir():
            continue
        total += path.stat().st_size
        if path.is_symlink() or path.suffix.lower() not in (".png",".html",".json",".css",".js",".txt",".csv",".svg",""):
            raise ValueError(path)
        if path.suffix == ".html":
            parser = Links()
            parser.feed(path.read_text())
            for key, url in parser.links:
                parts = urlsplit(url)
                if parts.scheme == "https" and key == "href":
                    if url.startswith(REPO) and os.getenv("PUBLIC_REPO") != "true":
                        raise ValueError("Private repository link")
                    continue
                if parts.scheme == "mailto" and key == "href":
                    if not parts.path or parts.path != os.getenv("REPORT_EMAIL"):
                        raise ValueError("Unexpected reporting address")
                    continue
                if path.name == "404.html" and parts.path:
                    if not parts.path.startswith(prefix):
                        raise ValueError("404 link outside deployment prefix")
                    parts = parts._replace(path=parts.path.removeprefix(prefix))
                target = (path.parent / parts.path).resolve() if parts.path else path
                if parts.scheme or parts.netloc or not target.is_relative_to(folder) or not target.is_file():
                    raise ValueError(f"Invalid link {path}: {url}")
    if total > 850_000_000:
        raise ValueError("Site over budget")
    if not preview:
        if (folder/"robots.txt").read_text() != f"Sitemap: {base}sitemap.txt\n":
            raise ValueError("Wrong sitemap URL")
        guide = (folder/"llms.txt").read_text()
        directory = json.loads((folder/"v1/index.json").read_bytes())
        for url in re.findall(r"\]\(([^)]+)\)", guide):
            target = (folder/url.removeprefix(base)).resolve()
            if not url.startswith(base) or not target.is_relative_to(folder) or not (
                    target.is_file() or (target/"index.html").is_file()):
                raise ValueError("Invalid guide link: "+url)
        for entry in directory["families"]:
            if f'[{entry["id"]}]({base}v1/{entry["metadata"]})' not in guide:
                raise ValueError("Missing family in guide")
        history = histories(revision_folder)
        validate_exports(folder/"v1", history)
        ids = set()
        for classification in ["catalog","restricted"]:
            obj = json.loads((folder/f"v1/{classification}.json").read_text())
            for record in obj["families"]:
                key = record["id"]
                ids.add(key)
                if record["terms"]["open"] != (classification=="catalog"):
                    raise ValueError("Wrong license collection")
                if not (folder/f"{key}/index.html").exists():
                    raise ValueError(key)
        ids.update(f"{key}@{r['revision']}" for key, rows in history.items() for r in rows)
        if {x.parent.name for x in folder.glob("f-*/index.html")} != ids:
            raise ValueError("Export and page counts differ")
    print(f"Local links and output checks passed: {total:,} bytes")


if __name__ == "__main__":
    import sys
    validate(ROOT / ("preview" if "--preview" in sys.argv else "dist"))
