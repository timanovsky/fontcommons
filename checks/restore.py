"""Restore evidence only from successful main builds of this repository's release workflow."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
from zipfile import BadZipFile, ZipFile

from checks.availability import cutoff, outage_status

ROOT = Path(".work/previous")


def download(run: int, name: str, folder: Path) -> None:
    subprocess.run(["gh", "run", "download", str(run), "--name", name, "--dir", str(folder)], check=True)


def restore_site(run: dict) -> None:
    """Pair cached specimens with the registry used by that successful release."""
    site = ROOT/"site"
    download(run["id"], "fontcommons", site)
    index = json.loads((site/"v1/index.json").read_bytes())
    if index["preview"] or index["commit"] != run["head_sha"]:
        raise ValueError("Unexpected specimen snapshot")
    # Full history is checked out for releases. Older artifacts do not contain
    # the registry, so recover it from the matching commit before going offline.
    try:
        data = subprocess.check_output(
            ["git", "show", run["head_sha"] + ":catalog/writing.json"], stderr=subprocess.PIPE)
    except subprocess.CalledProcessError:
        print("::warning::Prior registry unavailable. Skipping cross-version language samples.")
        return
    if json.loads(data)["version"] != index["registry_version"]:
        raise ValueError("Unexpected specimen registry")
    (site/"writing.json").write_bytes(data)


def restore_cache(run: dict) -> None:
    # A partial download must never be mounted by verify.sh.
    folder = ROOT/"incoming"
    try:
        download(run["id"], "verified-packages", folder)
        path = folder/"packages.zip"
        with ZipFile(path) as archive:
            if archive.read("commit").decode() != run["head_sha"]:
                raise ValueError("Wrong cache commit")
        target = ROOT.parent/"cache"
        target.mkdir(exist_ok=True)
        path.replace(target/path.name)
    except (subprocess.CalledProcessError, BadZipFile, OSError, ValueError, KeyError):
        print("No usable package cache. Running full verification.")


def restore(health: bool, cache: bool = False) -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    runs = json.loads(subprocess.check_output([
        "gh", "api", "repos/{owner}/{repo}/actions/workflows/verify.yml/runs?branch=main&status=success&per_page=1"
    ]))["workflow_runs"]
    if not runs:
        print("No prior main release")
        return
    run = runs[0]
    if run["event"] not in {"push", "schedule", "workflow_dispatch"} or run["head_branch"] != "main":
        raise ValueError("Unexpected release origin")
    if cache:
        restore_cache(run)
        return
    # A three-calendar-month interval can outlast GitHub's 90-day ledger.
    started = int(datetime.fromisoformat(run["created_at"].replace("Z", "+00:00")).timestamp())
    now = int(datetime.now(timezone.utc).timestamp())
    try:
        download(run["id"], "last-verified", ROOT/"ledger")
    except subprocess.CalledProcessError:
        if now < min(cutoff(started), started + 90 * 86400):
            raise
        print("::warning::Prior ledger unavailable after retention. Using fresh checks only.")
        return
    ledger = ROOT/"ledger"/"last-verified.json"
    state = json.loads(ledger.read_bytes())
    if state["commit"] != run["head_sha"]:
        raise ValueError("Unexpected verification history")
    ledger.replace(ROOT/"last-verified.json")
    if health:
        return
    report = json.loads(Path(".work/results/report.json").read_bytes())
    unavailable = set(report.get("unavailable", []))
    for key, prior in state["families"].items():
        path = Path("catalog/families")/(key+".json")
        if (path.is_file() and json.loads(path.read_bytes())["download"] in unavailable
                and outage_status(prior["checked"], report["at"]) != "expired"):
            # The short-lived site artifact is optional. The long-lived ledger
            # preserves the listing and its date even when images have expired.
            try:
                restore_site(run)
            except (subprocess.CalledProcessError, OSError, KeyError, ValueError):
                print("::warning::Prior specimen images unavailable")
                if (ROOT/"site").exists():
                    (ROOT/"site").rename(ROOT/"incomplete")
            break


if __name__ == "__main__":
    restore("--health" in sys.argv, "--cache" in sys.argv)
