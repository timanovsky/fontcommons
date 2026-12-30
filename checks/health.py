"""Check published snapshots independently of the job that built them."""
import json
from pathlib import Path
import time

from checks.availability import evidence, previous, retained
from checks.withdrawals import blocked


def check(root: Path, now: int) -> None:
    main, restricted = [json.loads((root / (name+".json")).read_bytes())
                        for name in ("catalog", "restricted")]
    for doc in (main, restricted):
        if doc["preview"] or doc["generated"] > now:
            raise ValueError("Preview or future snapshot. Review the last Pages deployment.")
        if any(doc[k] != main[k] for k in ("generated", "commit", "policy", "expires")):
            raise ValueError("Inconsistent snapshot versions")
    rows = main["families"] + restricted["families"]
    published = {r["id"]: r for r in rows}
    if len(published) != len(rows):
        raise ValueError("Duplicate family in live exports")
    current = set(published)
    catalog = root/"catalog"
    denied = set(json.loads((catalog/"blocked.json").read_bytes()))
    history = previous(root/".work/previous")
    ledger = root/".work/previous/last-verified.json"
    if ledger.is_file() and json.loads(ledger.read_bytes())["commit"] != main["commit"]:
        raise ValueError("Live site differs from the last successful release")
    expected, errors = set(), []
    terms = {}
    for path in (catalog/"licenses").glob("*.json"):
        rule = json.loads(path.read_bytes())
        terms[rule["id"]] = rule
    for path in (catalog/"families").glob("*.json"):
        family = json.loads(path.read_bytes())
        family.setdefault("credit", "")
        key = family["download"]
        entry = json.loads((catalog/"downloads"/(key+".json")).read_bytes())
        if blocked(key, entry, denied):
            continue
        prior = history.get(path.stem)
        status = retained(family, dict(entry, publisher=family["publisher"]), prior, main["generated"])
        if status == "expired":
            continue
        expected.add(path.stem)
        label = f"{path.stem} ({family['name']})"
        if path.stem not in current:
            errors.append(f"missing {label}")
            continue
        row = published[path.stem]
        if history and (not prior or prior != evidence(row) or
                        row["availability"] not in ("verified", status) or
                        (row["availability"] == "verified" and
                         not 0 <= main["generated"] - prior["checked"] < 7 * 86400)):
            errors.append(f"invalid verification date or availability for {label}")
        face = entry["members"][family["member"]] if "member" in family else entry["sha256"]
        if (row["family"] != family or row["file"] != dict(entry, publisher=family["publisher"]) or
                row["terms"] != terms[family["license"]] or row["info"]["font_hash"] != face or
                ("notice_sha256" in entry and row["info"]["notice"] != entry["notice_sha256"])):
            errors.append(f"metadata or digest mismatch for {label}")
    if errors or not current or current != expected:
        raise ValueError(f"Review {sorted(errors)} and unexpected listings {sorted(current-expected)}")
    print(len(current), "families online")


if __name__ == "__main__":
    check(Path.cwd(), int(time.time()))
