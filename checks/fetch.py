"""Fetch reviewed public URLs only. No cookies, proxies or implicit redirects."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
import ipaddress
import json
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from checks.catalog import ROOT, blocked, digest, load, read
from checks.cache import pinned


def fetch(url: str, limit: int, redirect: str | None = None) -> tuple[bytes, str, str]:
    for _ in range(6):
        parsed = urlsplit(url)
        host = parsed.hostname
        if not host or parsed.scheme != "https" or host != parsed.netloc:
            raise ValueError("Unexpected origin")
        results = socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)
        ips = [ipaddress.ip_address(item[4][0]) for item in results]
        if not ips or any(not addr.is_global or addr.is_multicast for addr in ips):
            raise ValueError("Non-public address")
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "data"
            # Resolve once, pin the connection to a checked IP and still verify TLS.
            proc = subprocess.run([
                "curl", "-q", "-4", "-gs", "--proto", "=https", "--noproxy", "*",
                "--max-time", "60", "--max-filesize", str(limit),
                "--resolve", f"{host}:443:{ips[0]}", "--user-agent",
                "FontCommons/1 (+https://github.com/timanovsky/fontcommons)",
                "--output", str(dest), "--write-out", "%{http_code} %{content_type}\n%{redirect_url}",
                url
            ], capture_output=True, timeout=65)
            if proc.returncode:
                raise OSError(f"curl status {proc.returncode}")
            status, _, target = proc.stdout.decode().partition("\n")
            code, _, content_type = status.partition(" ")
            if code == "200":
                if not 0 < dest.stat().st_size <= limit:
                    raise ValueError("Unexpected size")
                return dest.read_bytes(), host, content_type.split(";")[0].lower().strip()[:100]
            if code not in {"301", "302", "303", "307", "308"}:
                raise ValueError("HTTP " + code)
            url = urljoin(url, target)
            if not redirect or urlsplit(url).hostname != redirect:
                raise ValueError("Unapproved redirect")
    raise ValueError("Too many redirects")


class NoticeText(HTMLParser):
    """Ignore the dynamic navigation and form tokens outside the publisher's main content."""
    def __init__(self):
        super().__init__()
        self.inside = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "main":
            self.inside = True

    def handle_endtag(self, tag):
        if tag == "main":
            self.inside = False

    def handle_data(self, data):
        if self.inside:
            self.parts.append(data)


def notice_text_hash(body: bytes) -> str:
    page = NoticeText()
    page.feed(body.decode("utf-8"))
    page.close()
    text = " ".join(" ".join(page.parts).split())
    if not text or page.inside:
        raise ValueError("Missing or incomplete publisher text")
    return digest(text.encode())


def verify(item: dict, source: dict) -> tuple[bytes, dict]:
    body, host, media = fetch(item["url"], item["bytes"], source.get("redirect"))
    if media in ("text/html", "application/xhtml+xml") or body.lstrip().startswith(b"<"):
        raise ValueError("Unexpected HTML response")
    if digest(body) != item["sha256"] or len(body) != item["bytes"]:
        raise ValueError("Changed file")
    notice, _, _ = fetch(item["notice"], 2_000_000)
    if item["notice"].startswith("https://fonts.google.com/download/list?family="):
        manifest = json.loads(notice.removeprefix(b")]}'\n"))["manifest"]
        refs = {r["url"] for r in manifest["fileRefs"]}
        if item["url"] not in refs:
            raise ValueError("File removed from Google manifest")
    if "notice_sha256" in item:
        if digest(notice) != item["notice_sha256"]:
            raise ValueError("Changed notice")
    elif (item["notice_phrase"] not in notice.decode("utf-8") or
          notice_text_hash(notice) != source["notice_text_sha256"]):
        raise ValueError("Publisher text changed. Review license evidence.")
    return body, {"checked": int(time.time()), "notice": digest(notice),
                  "host": host, "media": media, "status": 200}


def network_failure(exc: Exception) -> bool:
    """A publisher outage may retain a listing. Evidence or policy failures may not."""
    if isinstance(exc, (socket.gaierror, subprocess.TimeoutExpired)):
        return True
    if type(exc) is OSError:
        return str(exc) in {f"curl status {n}" for n in (6, 7, 18, 28, 52, 55, 56)}
    if type(exc) is ValueError and str(exc).startswith("HTTP "):
        return str(exc)[5:].isdigit() and 400 <= int(str(exc)[5:]) <= 599
    return False


def main(review: bool = False) -> None:
    families, entries, _ = load()
    if review:
        from checks.catalog import review_packages
        selected = review_packages(families, ROOT / ".work/changed.json")
        entries = {key: entries[key] for key in selected}
    sources = read(ROOT / "catalog/sources.json")
    work = ROOT / ".work/input"
    work.mkdir(parents=True, exist_ok=True)
    results = {}
    denied = set(read(ROOT/"catalog/blocked.json"))
    hits = ROOT / ".work/hits.json"
    cached = set(read(hits)) if hits.exists() else set()

    def check(pair: tuple[str, dict]) -> tuple[str, dict]:
        key, item = pair
        if blocked(key, item, denied):
            return key, {"error": "Blocked"}
        if key in cached and pinned(item):
            return key, {"cached": True}
        offline = True
        for attempt in range(2):
            try:
                body, evidence = verify(item, sources[item["publisher"]])
                if key not in cached:
                    (work / item["sha256"]).write_bytes(body)
                return key, evidence
            except (ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired) as exc:
                # Never log a redirect URL or server-supplied response body.
                offline = offline and network_failure(exc)
                error = {"error": str(exc)[:100] if type(exc) in (ValueError, OSError) else type(exc).__name__}
                print(key, "unavailable", error["error"], flush=True)
                if attempt == 0:
                    time.sleep(3)
        return key, error | {'unavailable': offline}

    # Start the slowest publishers alongside the bulk Google queue. Bound
    # concurrent large archives separately from the small directory files.
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=8) as google, ThreadPoolExecutor(max_workers=4) as other:
        jobs = []
        for key, item in sorted(entries.items(), key=lambda pair: (
                "notice_phrase" not in pair[1], -pair[1]["bytes"])):
            pool = google if item["publisher"] == "Google Fonts" else other
            jobs.append(pool.submit(check, (key, item)))
        for job in as_completed(jobs):
            key, evidence = job.result()
            results[key] = evidence
            if len(results) % 200 == 0:
                print(len(results), "downloads checked", flush=True)
    reused = sum(bool(r.get("cached")) for r in results.values())
    print(f"Download and notice checks: {len(results)-reused} live, {reused} cached in {time.monotonic()-start:.1f}s", flush=True)
    (work / "checks.json").write_text(json.dumps(results))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", action="store_true")
    main(parser.parse_args().review)
