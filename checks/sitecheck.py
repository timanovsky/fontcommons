"""Verify local navigation, download eligibility and static output boundaries."""
import json
import re
from jsonschema import Draft202012Validator

from checks.browse import PAGE_SIZE, deltas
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
            if key in ("src", "href", "data-coverage") and value:
                self.links.append((key, value))


def validate_browser(folder: Path, rows: list[dict]) -> None:
    home = (folder/"index.html").read_text()
    ids = [r["id"] for r in rows]
    for offset in range(0, max(1, len(ids)), PAGE_SIZE):
        number = offset//PAGE_SIZE+1
        text = home if not offset else (folder/f"browse-{number}.html").read_text()
        if re.findall(r'<article class="card" data-key="([^"]+)"', text) != ids[offset:offset+PAGE_SIZE]:
            raise ValueError("Unexpected static browse page contents")
        if offset+PAGE_SIZE < len(ids) and f'href="browse-{number+1}.html"' not in text:
            raise ValueError("Missing static browse link")

    def data(name, key, variable):
        paths = list((folder/"assets").glob(name+".*.js"))
        if len(paths) != 1 or f'{key}="assets/{paths[0].name}"' not in home:
            raise ValueError("Missing browser asset: "+name)
        return json.loads(paths[0].read_text().removeprefix("window."+variable+"=").removesuffix(";\n"))

    if [r["key"] for r in data("browse", "src", "fontRows")] != ids:
        raise ValueError("Search index differs from catalog")
    if data("coverage", "data-coverage", "fontCoverage") != {
            r["id"]: deltas(r["info"]["ranges"]) for r in rows}:
        raise ValueError("Character coverage differs from catalog")
    if 'data-ranges=' in home or 'src="assets/coverage.' in home:
        raise ValueError("Character coverage must load on demand")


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
    validate_browser(root.parent, rows)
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
        if path.suffix in (".js", ".css"):
            if (path.parent != folder/"assets" or
                    not re.fullmatch(r"(app|main|browse|coverage)\.[0-9a-f]{16}\.(js|css)", path.name) or
                    path.name.split(".")[1] != digest(path.read_bytes())[:16]):
                raise ValueError("Incorrect browser asset fingerprint: "+path.name)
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
