"""Inspect pinned bytes inside the networkless verification container."""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import stat
import subprocess
import tempfile
import time
import unicodedata
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

from checks.catalog import ROOT, blocked, inspection_key, load, read, digest

MB = 1024 * 1024


def unpack(data: bytes, entry: dict) -> dict[str, bytes]:
    if digest(data) != entry["sha256"] or len(data) != entry["bytes"]:
        raise ValueError("Digest mismatch")
    if entry["format"] != "zip":
        return {"face." + entry["format"]: data}
    members, seen = {}, set()
    with ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
        if len(infos) > 512 or sum(i.file_size for i in infos) > 512 * MB:
            raise ValueError("ZIP limits")
        for info in infos:
            name = info.filename
            path = PurePosixPath(name)
            token = unicodedata.normalize("NFC", name.rstrip("/")).casefold()
            mode = info.external_attr >> 16
            if (not token or token in seen or info.orig_filename != name or
                    path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name or
                    path.as_posix() != name.rstrip("/") or info.flag_bits & 1 or
                    stat.S_IFMT(mode) not in (0, stat.S_IFDIR, stat.S_IFREG) or
                    info.file_size > 128 * MB or info.file_size > max(info.compress_size, 1)*250):
                raise ValueError("Invalid archive member")
            seen.add(token)
            if info.is_dir():
                if info.file_size:
                    raise ValueError("Directory with payload")
                continue
            if name not in entry["members"]:
                raise ValueError("Unlisted member")
            content = archive.read(info)
            if digest(content) != entry["members"][name]:
                raise ValueError("Member hash mismatch")
            if not name.lower().endswith((".otf", ".ttf")):
                if not (re.fullmatch(r"(?i)(?:license|authors|readme(?:\.[a-z0-9.-]+)?|[a-z0-9_.-]+\.txt)", path.name)
                        and len(content) <= MB and b"\0" not in content
                        and not content.startswith((b"MZ", b"PK", b"#!", b"\x7fELF"))):
                    raise ValueError("Unexpected payload")
            members[name] = content
    if members.keys() != entry["members"].keys():
        raise ValueError("Member inventory mismatch")
    return members


def scanner_version() -> str:
    version = subprocess.check_output(["clamdscan", "-c", "checks/clamd.conf", "--version"], text=True, timeout=20).strip()
    # ClamAV reports the daily database time in local time. Container uses UTC.
    stamp = time.mktime(time.strptime(version.split("/")[-1], "%a %b %d %H:%M:%S %Y"))
    if not 0 <= time.time() - stamp < 48 * 3600:
        raise ValueError("Stale antivirus signatures")
    return version


def antivirus(paths: list[Path]) -> None:
    # The container has one resident engine. Inspect every original and every member.
    for path in paths:
        check = subprocess.run(["clamdscan", "-c", "checks/clamd.conf", "--no-summary", str(path)],
                               capture_output=True, text=True, timeout=120)
        if check.returncode or check.stdout.strip() != f"{path}: OK" or check.stderr.strip():
            raise ValueError("Antivirus detection or incomplete scan")


def inspect(data: bytes, entry: dict, preview: bool) -> dict[str, bytes]:
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder)
        original = base / "original"
        original.write_bytes(data)
        if not preview:
            antivirus([original])
        parts = unpack(data, entry)
        for i, (name, raw) in enumerate(parts.items()):
            item = base / f"member-{i}"
            item.write_bytes(raw)
            if not preview and entry["format"] == "zip":
                antivirus([item])
            if name.lower().endswith((".otf", ".ttf")):
                expected = b"OTTO" if name.lower().endswith(".otf") else b"\0\1\0\0"
                if not raw.startswith(expected):
                    raise ValueError("Incorrect font signature")
                if not preview:
                    proc = subprocess.run(["ots-sanitize", str(item)], capture_output=True, timeout=30)
                    if proc.returncode or b"ERROR:" in proc.stderr or b"discard" in proc.stderr.lower():
                        raise ValueError("OpenType validation failed: " + proc.stderr.decode(errors="replace")[:80])
        return parts

def probes(raw: bytes, chars: list[int]) -> dict:
    points = set(chars)
    passed = {}
    with tempfile.NamedTemporaryFile() as file:
        file.write(raw)
        file.flush()
        for name, (tag, sample) in read(ROOT / "catalog/languages.json").items():
            if not set(map(ord,sample)) <= points:
                continue
            output = subprocess.check_output(["hb-shape","-O","json","--no-glyph-names",
                                             "--language="+tag, file.name, sample],timeout=10)
            glyphs = json.loads(output)
            if glyphs and all(x["g"] != 0 for x in glyphs):
                passed[name] = sample
    return passed


def examine(raw: bytes, family: dict, image: Path) -> dict:
    from fontTools.ttLib import TTFont
    from fontTools.unicodedata import script, script_name
    from collections import Counter
    from PIL import Image, ImageDraw, ImageFont, features

    font = TTFont(io.BytesIO(raw), lazy=False)
    chars = sorted(c for c, g in (font.getBestCmap() or {}).items() if font.getGlyphID(g))
    if not chars or any(ord(c) not in chars for c in family["specimen"] if c != " "):
        raise ValueError("Missing specimen characters")
    ranges = []
    for value in chars:
        if not ranges or ranges[-1][1] != value - 1:
            ranges.append([value, value])
        else:
            ranges[-1][1] = value
    counts = Counter(script(chr(c)) for c in chars if chr(c).isalpha())
    scripts = [script_name(tag) for tag, n in counts.most_common() if n >= 10 and tag not in ("Zyyy","Zinh","Zzzz")]
    names = font["name"]
    axes = {a.axisTag: [a.minValue, a.defaultValue, a.maxValue] for a in font["fvar"].axes} if "fvar" in font else {}
    if not features.check("raqm"):
        raise RuntimeError("Pillow needs libraqm for shaped specimens")
    face = ImageFont.truetype(io.BytesIO(raw), 220)
    word = family["specimen"]
    left, top, right, bottom = face.getbbox(word)
    if not (0 < right-left < 12000 and 0 < bottom-top < 1000):
        raise ValueError("Invalid sample dimensions")
    pic = Image.new("L", (right-left+32, bottom-top+32))
    ImageDraw.Draw(pic).text((16-left,16-top),word,font=face,fill=255)
    if not pic.getbbox():
        raise ValueError("Blank specimen")
    pic = pic.crop(pic.getbbox())
    pic.thumbnail((1020,245), Image.Resampling.LANCZOS)
    ink = Image.new("RGBA",pic.size,(28,27,25,0))
    ink.putalpha(pic)
    ink.save(image, optimize=True)
    return dict(ranges=ranges, languages=probes(raw,chars), scripts=scripts, characters=len(chars), axes=axes,
                font_hash=digest(raw), version=names.getDebugName(5),
                style=names.getDebugName(17) or names.getDebugName(2) or "Regular",
                embedded_name=names.getDebugName(1), fsType=font["OS/2"].fsType,
                copyright=names.getDebugName(0) or "", size=len(raw))


def scan(preview: bool) -> None:
    families, downloads, licenses = load()
    workspace = ROOT / ".work"
    folder = workspace / "input"
    output = workspace / "results"
    output.mkdir(exist_ok=True)
    checks = {} if preview else read(folder / "checks.json")
    denied = set(read(ROOT / "catalog/blocked.json"))
    results, errors = {}, {}
    engine = "Preview only" if preview else scanner_version()
    hb = subprocess.check_output(["hb-shape", "--version"], text=True, timeout=5).splitlines()[0]
    for key, entry in downloads.items():
        if blocked(key, entry, denied):
            errors[key] = "Blocked"
            continue
        try:
            outcome = checks.get(key, {})
            if not preview and "checked" not in outcome:
                raise ValueError(outcome.get("error", "Missing check"))
            raw = (folder / entry["sha256"]).read_bytes()
            parts = inspect(raw, entry, preview)
            batch = {}
            for slug, meta in families.items():
                if meta["download"] == key:
                    face = parts[meta.get("member","face."+entry["format"])]
                    batch[slug] = examine(face, meta, output / (slug+".png")) | outcome
            results.update(batch)
        except Exception as exc:
            errors[key] = f"{type(exc).__name__}: {str(exc)[:110]}"
            print(key, ascii(errors[key]), flush=True)
    print(len(results), "families,", len(errors), "excluded downloads")
    report = dict(preview=preview, engine=engine, shaping=hb, at=int(time.time()), commit=os.getenv("GITHUB_SHA","local"),
                  records=inspection_key(families, downloads, licenses),
                  results=results, errors=errors)
    (output / "report.json").write_text(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview",action="store_true")
    scan(parser.parse_args().preview)
