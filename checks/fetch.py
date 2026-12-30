"""Fetch reviewed public URLs only. No cookies, proxies or implicit redirects."""
from __future__ import annotations

import ipaddress
import json
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from checks.catalog import ROOT, digest, load, read


def fetch(url: str, limit: int, redirect: str | None = None) -> bytes:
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
                "--output", str(dest), "--write-out", "%{http_code} %{redirect_url}",
                url
            ], capture_output=True, timeout=65)
            if proc.returncode:
                raise OSError(f"curl status {proc.returncode}")
            code, _, target = proc.stdout.decode().partition(" ")
            if code == "200":
                if not 0 < dest.stat().st_size <= limit:
                    raise ValueError("Unexpected size")
                return dest.read_bytes()
            if code not in {"301", "302", "303", "307", "308"}:
                raise ValueError("HTTP " + code)
            url = urljoin(url, target)
            if not redirect or urlsplit(url).hostname != redirect:
                raise ValueError("Unapproved redirect")
    raise ValueError("Too many redirects")


def main() -> None:
    _, entries, _ = load()
    sources = read(ROOT / "catalog/sources.json")
    work = ROOT / ".work/input"
    work.mkdir(parents=True, exist_ok=True)
    results = {}
    for key, item in entries.items():
        for attempt in range(2):
            try:
                body = fetch(item["url"], item["bytes"], sources[item["publisher"]].get("redirect"))
                if digest(body) != item["sha256"] or len(body) != item["bytes"]:
                    raise ValueError("Changed file")
                notice = fetch(item["notice"], 2_000_000)
                if "notice_sha256" in item:
                    if digest(notice) != item["notice_sha256"]:
                        raise ValueError("Changed notice")
                elif item["notice_phrase"] not in notice.decode(errors="replace"):
                    raise ValueError("License evidence unavailable")
                (work / item["sha256"]).write_bytes(body)
                results[key] = {"checked": int(time.time()), "notice": digest(notice)}
                print(key, "matched", flush=True)
                break
            except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
                # Never log a redirect URL or server-supplied response body.
                results[key] = {"error": str(exc)[:100] if type(exc) in (ValueError, OSError) else type(exc).__name__}
                print(key, "unavailable", results[key]["error"], flush=True)
                if attempt == 0:
                    time.sleep(3)
        time.sleep(0.5)
    (work / "checks.json").write_text(json.dumps(results))


if __name__ == "__main__":
    main()
