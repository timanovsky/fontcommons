"""Check published snapshots independently of the job that built them."""
import json
from pathlib import Path
import time

from checks.withdrawals import blocked


def check(root: Path, now: int) -> None:
    main, restricted = [json.loads((root / (name+".json")).read_bytes())
                        for name in ("catalog", "restricted")]
    for doc in (main, restricted):
        if (doc["preview"] or not 0 <= now - doc["generated"] < 30*3600 or
                doc["expires"] <= now):
            raise ValueError("Snapshot stale or unavailable. Review the last Pages deployment.")
        if any(doc[k] != main[k] for k in ("generated", "commit", "policy", "expires")):
            raise ValueError("Inconsistent snapshot versions")
    current = {r["id"] for r in main["families"] + restricted["families"]}
    catalog = root/"catalog"
    denied = set(json.loads((catalog/"blocked.json").read_bytes()))
    expected = set()
    for path in (catalog/"families").glob("*.json"):
        key = json.loads(path.read_bytes())["download"]
        entry = json.loads((catalog/"downloads"/(key+".json")).read_bytes())
        if not blocked(key, entry, denied):
            expected.add(path.stem)
    if not current or expected != current:
        raise ValueError(f"Review missing listings {sorted(expected-current)} and unexpected listings {sorted(current-expected)}")
    print(len(current), "families online")


if __name__ == "__main__":
    check(Path.cwd(), int(time.time()))
