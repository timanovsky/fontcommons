"""Inspect pinned bytes inside the networkless verification container."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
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

from checks import cache
from checks.writing import is_text_face, normalize, registry, specimens
from checks.catalog import ROOT, blocked, inspection_key, load, read, digest

MB = 1024 * 1024

# This specific DejaVu 2.37 release includes six reviewed XML files.
# Scan them as inert bytes. Never load them as fontconfig settings.
DEJAVU_237 = "7576310b219e04159d35ff61dd4a4ec4cdba4f35c00e002a136f00e96a908b0a"


def additional_members(data: bytes, kind: str):
    """Stream reviewed 7z and gzip-compressed tar releases, never extract paths."""
    magic, fmt, compression = {
        "7z": (b"7z\xbc\xaf\x27\x1c", "7zip", "none"),
        "tar.gz": (b"\x1f\x8b", "tar", "gzip"),
    }[kind]
    if not data.startswith(magic):
        raise ValueError("Incorrect archive signature")
    from libarchive import memory_reader

    total = 0
    with memory_reader(data, format_name=fmt, filter_name=compression) as archive:
        for i, item in enumerate(archive):
            size = item.size
            if (i >= 512 or size is None or not 0 <= size <= 128 * MB or
                    not isinstance(item.pathname, str) or item.linkpath is not None or
                    not (item.isdir or item.isreg) or (item.isdir and size)):
                raise ValueError("Invalid archive entry")
            total += size
            if total > min(512 * MB, len(data) * 250):
                raise ValueError("Archive limits")
            content = bytearray()
            for block in item.get_blocks(65536):
                if len(content) + len(block) > size:
                    raise ValueError("Oversize archive member")
                content.extend(block)
            if len(content) != size:
                raise ValueError("Truncated archive member")
            yield item.pathname, item.isdir, bytes(content)


def zip_members(data: bytes):
    with ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
        if len(infos) > 512 or sum(i.file_size for i in infos) > 512 * MB:
            raise ValueError("ZIP limits")
        for info in infos:
            mode = info.external_attr >> 16
            if (info.orig_filename != info.filename or info.flag_bits & 1 or
                    stat.S_IFMT(mode) not in (0, stat.S_IFDIR, stat.S_IFREG) or
                    info.file_size > 128 * MB or info.file_size > max(info.compress_size, 1)*250):
                raise ValueError("Invalid archive member")
            if (stat.S_ISDIR(mode) and not info.is_dir()) or (stat.S_ISREG(mode) and info.is_dir()):
                raise ValueError("ZIP directory type mismatch")
            if info.is_dir() and info.file_size:
                raise ValueError("Directory with payload")
            yield info.filename, info.is_dir(), archive.read(info)


def checked_members(data: bytes, entry: dict):
    if digest(data) != entry["sha256"] or len(data) != entry["bytes"]:
        raise ValueError("Digest mismatch")
    kind = entry["format"]
    if kind == "woff":
        if (not data.startswith(b"wOFF") or len(data) < 44 or
                int.from_bytes(data[8:12], "big") != len(data) or
                not 0 < int.from_bytes(data[16:20], "big") <= min(128 * MB, len(data) * 250)):
            raise ValueError("Invalid WOFF header")
        yield "face.woff", data
        return
    if kind in ("ttf", "otf"):
        yield "face." + kind, data
        return
    members, seen = set(), set()
    stream = zip_members(data) if kind == "zip" else additional_members(data, kind)
    for name, directory, content in stream:
        path = PurePosixPath(name)
        token = unicodedata.normalize("NFC", name.rstrip("/")).casefold()
        if (not path.parts or not token or token in seen or path.is_absolute() or ".." in path.parts or
                "\\" in name or ":" in name or not name.isprintable() or
                path.as_posix() != (name.rstrip("/") if directory else name)):
            raise ValueError("Invalid archive member")
        seen.add(token)
        if directory:
            continue
        if name not in entry["members"]:
            raise ValueError("Unlisted member")
        if digest(content) != entry["members"][name]:
            raise ValueError("Member hash mismatch")
        if not name.lower().endswith((".otf", ".ttf")):
            fontconfig = (entry["sha256"] == DEJAVU_237 and
                          name.startswith("dejavu-fonts-ttf-2.37/fontconfig/") and
                          name.endswith(".conf"))
            doc = re.fullmatch(r"(?i)(?:license|authors|bugs|news|copying|changelog|todo|"
                               r"readme(?:\.[a-z0-9.-]+)?|[a-z0-9_.-]+\.txt)", path.name)
            limit = (1_544_005 if entry["sha256"] == DEJAVU_237 and
                     name == "dejavu-fonts-ttf-2.37/status.txt" else MB)
            if not ((doc or fontconfig) and len(content) <= limit and b"\0" not in content
                    and not content.startswith((b"MZ", b"PK", b"#!", b"\x7fELF"))):
                raise ValueError("Unexpected payload")
        members.add(name)
        yield name, content
    if members != entry["members"].keys():
        raise ValueError("Member inventory mismatch")


def unpack(data: bytes, entry: dict) -> dict[str, bytes]:
    return dict(checked_members(data, entry))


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
        path = path.resolve()
        # Allow the daemon to report its own bounded scan timeout before killing the client.
        check = subprocess.run(["clamdscan", "-c", "checks/clamd.conf", "--no-summary", str(path)],
                               capture_output=True, text=True, timeout=270)
        if check.returncode or check.stdout.strip() != f"{path}: OK" or check.stderr.strip():
            raise ValueError("Antivirus detection or incomplete scan")


def inspect(data: bytes, entry: dict, preview: bool,
            selected: set[str] | None = None) -> dict[str, bytes]:
    """Scan all archive members. Retain only the faces requested for rendering."""
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder)
        original = base / "original"
        original.write_bytes(data)
        if not preview:
            antivirus([original])
        original.unlink()
        parts = {}
        for i, (name, raw) in enumerate(checked_members(data, entry)):
            item = base / f"member-{i}"
            item.write_bytes(raw)
            if not preview and "members" in entry:
                antivirus([item])
            if name.lower().endswith((".otf", ".ttf", ".woff")):
                expected = {"otf": b"OTTO", "ttf": b"\0\1\0\0", "woff": b"wOFF"}[name.lower().split(".")[-1]]
                if not raw.startswith(expected):
                    raise ValueError("Incorrect font signature")
                if not preview:
                    proc = subprocess.run(["ots-sanitize", str(item)], capture_output=True, timeout=30)
                    if proc.returncode or b"ERROR:" in proc.stderr or b"discard" in proc.stderr.lower():
                        raise ValueError("OpenType validation failed: " + proc.stderr.decode(errors="replace")[:80])
            item.unlink()
            if selected is None or name in selected:
                parts[name] = raw
        if selected is not None and selected != parts.keys():
            raise ValueError("Missing requested face")
        return parts


def script_counts(chars: list[int], family: dict, rules: dict) -> Counter[str]:
    from fontTools.unicodedata import script

    if not is_text_face(family, rules):
        return Counter()
    return Counter(script(chr(c)) for c in chars if chr(c).isalpha())


def examine(raw: bytes, family: dict, image: Path, rules: dict) -> dict:
    from fontTools.ttLib import TTFont
    from fontTools.unicodedata import script_name
    from PIL import Image, ImageFont, features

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
    counts = script_counts(chars, family, rules)
    scripts = [script_name(tag) for tag, n in counts.most_common() if n >= 10 and tag not in ("Zyyy","Zinh","Zzzz")]
    names = font["name"]
    axes = {a.axisTag: [a.minValue, a.defaultValue, a.maxValue] for a in font["fvar"].axes} if "fvar" in font else {}
    if not features.check("raqm"):
        raise RuntimeError("Pillow needs libraqm for shaped specimens")
    face = ImageFont.truetype(io.BytesIO(raw), 220)
    word = family["specimen"]
    # COLRv1 emoji may contain paints without a monochrome outline.
    # Ask HarfBuzz to render the color layers rather than showing a blank box.
    left, top, right, bottom = face.getbbox(word)
    if right-left >= 12000 or bottom-top >= 1000:
        raise ValueError("Oversized specimen")
    if "COLR" in font and font["COLR"].version == 1 and not face.getmask(word).getbbox():
        with tempfile.NamedTemporaryFile() as source:
            source.write(raw)
            source.flush()
            rendered = subprocess.run(
                ["hb-view", "-O", "png", "--font-size=220", "--background=00000000",
                 "--foreground=1c1b19", source.name, "--", word],
                capture_output=True, timeout=15, check=True)
        with Image.open(io.BytesIO(rendered.stdout)) as pic:
            if not (0 < pic.width < 12000 and 0 < pic.height < 1000):
                raise ValueError("Invalid color specimen size")
            ink = pic.convert("RGBA")
            if not ink.getbbox():
                raise ValueError("Blank color specimen")
            ink = ink.crop(ink.getbbox())
            ink.thumbnail((1020,245), Image.Resampling.LANCZOS)
            ink.save(image)
    else:
        monochrome(image, face, word)
    return dict(ranges=ranges, **specimens(raw, chars, counts, image, rules), scripts=scripts, characters=len(chars), axes=axes,
                font_hash=digest(raw), version=names.getDebugName(5),
                style=names.getDebugName(17) or names.getDebugName(2) or "Regular",
                embedded_name=names.getDebugName(1), fsType=font["OS/2"].fsType,
                copyright=names.getDebugName(0) or "", size=len(raw))


def monochrome(image: Path, face, word: str) -> None:
    from PIL import Image, ImageDraw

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
    ink.save(image)


def scan_one(job: tuple) -> tuple[str, dict, str]:
    key, entry, families, outcome, rules, preview = job
    workspace = ROOT / ".work"
    try:
        if not preview and "checked" not in outcome:
            raise ValueError(outcome.get("error", "Missing check"))
        raw = (workspace / "input" / entry["sha256"]).read_bytes()
        selected = {f.get("member", "face." + entry["format"]) for f in families.values()}
        parts = inspect(raw, entry, preview, selected)
        batch = {}
        for slug, meta in families.items():
            face = parts[meta.get("member", "face."+entry["format"])]
            image = workspace / "results" / (slug+".png")
            batch[slug] = examine(face, meta, image, rules) | outcome
        return key, batch, ""
    except Exception as exc:
        return key, {}, f"{type(exc).__name__}: {str(exc)[:110]}"


def scan(preview: bool, use_cache: bool = False, review: bool = False) -> None:
    families, downloads, licenses = load()
    rules = registry()
    workspace = ROOT / ".work"
    folder = workspace / "input"
    output = workspace / "results"
    output.mkdir(exist_ok=True)
    checks = {} if preview else read(folder / "checks.json")
    denied = set(read(ROOT / "catalog/blocked.json"))
    results, errors = {}, {}
    engine = "Preview only" if preview else scanner_version()
    hb = subprocess.check_output(["hb-shape", "--version"], text=True, timeout=5).splitlines()[0]
    grouped = cache.group(families, downloads)
    if review:
        from checks.catalog import review_packages
        selected = review_packages(families, workspace/"changed.json")
        downloads = {key: downloads[key] for key in selected}
    commit = os.getenv("GITHUB_SHA", "local")
    reused = {}
    if use_cache and not preview and (workspace/"reused.json").is_file():
        reused = json.loads((workspace/"reused.json").read_bytes())
    reused_dates = []
    jobs = []
    for key, entry in downloads.items():
        if blocked(key, entry, denied):
            errors[key] = "Blocked"
            continue
        outcome = checks.get(key, {})
        if key in reused and ("checked" in outcome or (outcome.get("cached") and cache.pinned(entry))):
            # Mutable URLs must pass the current download and notice checks.
            evidence = outcome if "checked" in outcome else {}
            results.update({slug: info | evidence for slug, info in reused[key]["results"].items()})
            reused_dates.append(reused[key]["since"])
            continue
        jobs.append((key, entry, grouped[key], outcome, rules, preview))
    start = time.monotonic()
    with ProcessPoolExecutor(max_workers=2) as pool:
        for i, (key, batch, error) in enumerate(pool.map(scan_one, jobs), 1):
            if error:
                errors[key] = error
                print(key, ascii(error), flush=True)
            else:
                results.update(batch)
            if i % 100 == 0:
                print(i, "packages inspected", flush=True)
        inspected = time.monotonic()
        print(f"Inspection and rendering: {len(reused_dates)} packages reused in {inspected-start:.1f}s", flush=True)
        if use_cache and not preview:
            cache.save(output, commit, downloads, grouped, licenses, results, reused)
        normalizing = time.monotonic()
        normalize(output, results, pool)
        print(f"Specimen normalization: {time.monotonic()-normalizing:.1f}s", flush=True)
    print(len(results), "families,", len(errors), "excluded downloads")
    report = dict(preview=preview, partial=review, engine=engine, shaping=hb, at=int(time.time()), commit=commit,
                  reused=len(reused_dates), oldest_reused=min(reused_dates, default=None),
                  records=inspection_key(families, downloads, licenses),
                  results=results, errors=errors,
                  unavailable=[key for key in errors if checks.get(key, {}).get("unavailable")])
    (output / "report.json").write_text(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preview",action="store_true")
    mode.add_argument("--cache", action="store_true")
    mode.add_argument("--review", action="store_true")
    args = parser.parse_args()
    scan(args.preview, args.cache, args.review)
