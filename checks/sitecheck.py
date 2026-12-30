"""Verify local navigation, download eligibility and static output boundaries."""
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from checks.catalog import ROOT


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ("src", "href") and value:
                self.links.append((key, value))


def validate(folder: Path) -> None:
    preview = folder.name == "preview"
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
                    continue
                if url == "/fontcommons/" and path.name == "404.html":
                    continue
                if path.name == "404.html" and parts.path.startswith("/fontcommons/"):
                    parts = parts._replace(path=parts.path.removeprefix("/fontcommons/"))
                target = (path.parent / parts.path).resolve() if parts.path else path
                if parts.scheme or parts.netloc or not target.is_relative_to(folder) or not target.is_file():
                    raise ValueError(f"Invalid link {path}: {url}")
    if total > 500_000_000:
        raise ValueError("Site over budget")
    if not preview:
        ids = set()
        for classification in ["catalog","restricted"]:
            obj = json.loads((folder/f"v1/{classification}.json").read_text())
            for record in obj["families"]:
                key = record["id"]
                ids.add(key)
                if record["terms"]["open"] != (classification=="catalog"):
                    raise ValueError("Wrong license collection")
                if not (folder/f"fonts/{key}/index.html").exists():
                    raise ValueError(key)
        if {x.parent.name for x in (folder/"fonts").glob("*/index.html")} != ids:
            raise ValueError("Export and page counts differ")
    print(f"Local links and output checks passed: {total:,} bytes")


if __name__ == "__main__":
    import sys
    validate(ROOT / ("preview" if "--preview" in sys.argv else "dist"))
