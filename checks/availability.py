"""Carry only prior successful checks of the same publisher download across outages."""
from calendar import monthrange
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

WARNING = 49 * 86400


def cutoff(checked: int) -> int:
    before = datetime.fromtimestamp(checked, timezone.utc)
    month = (before.month + 2) % 12 + 1
    year = before.year + int(month < before.month)
    day = min(before.day, monthrange(year, month)[1])
    return int(before.replace(year=year, month=month, day=day).timestamp())


def outage_status(checked: int, at: int) -> str:
    if not 0 < checked <= at:
        raise ValueError("Invalid last verified time")
    if at >= cutoff(checked):
        return "expired"
    return "warning" if at - checked > WARNING else "unconfirmed"


def identity(family: dict, file: dict) -> str:
    # Include the actual URL, notice, all member hashes and the selected face.
    data = [family["download"], family["face_id"], family.get("member"), family["license"], file]
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def evidence(row: dict) -> dict:
    info = row["info"]
    return dict(identity=identity(row["family"], row["file"]),
                **{k: info[k] for k in ("checked", "notice", "host", "media", "status", "font_hash")})


def previous(root: Path) -> dict:
    path = root / "last-verified.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_bytes())["families"]


def retained(family: dict, file: dict, prior: dict, at: int) -> str | None:
    if not prior or prior["identity"] != identity(family, file):
        return None
    face = file["members"][family["member"]] if "member" in family else file["sha256"]
    if (prior["status"] != 200 or prior["font_hash"] != face or
            ("notice_sha256" in file and prior["notice"] != file["notice_sha256"])):
        raise ValueError("Invalid previous verification")
    return outage_status(prior["checked"], at)
