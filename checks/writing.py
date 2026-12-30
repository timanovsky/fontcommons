"""Versioned character, shaping and image evidence for the exact selected face."""
from __future__ import annotations

import io
import json
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from jsonschema import Draft202012Validator

from checks.catalog import ROOT, digest, read


def definition_hash(item: dict) -> str:
    return digest(json.dumps(item, sort_keys=True).encode())


def registry() -> dict:
    data = read(ROOT/"catalog/writing.json")
    Draft202012Validator(read(ROOT/"schema/writing.json")).validate(data)
    for item in data["languages"].values():
        if not set(item["scripts"]) <= data["scripts"].keys():
            raise ValueError("Unknown script in language definition")
    seen = set()
    for review in data["reviews"]:
        if review["language"] not in data["languages"] or review["version"] != data["version"]:
            raise ValueError("Review does not match this registry")
        identity = (review["font_hash"], review["language"])
        if identity in seen or definition_hash(data["languages"][review["language"]]) != review["definition_hash"]:
            raise ValueError("Duplicate or outdated language review")
        seen.add(identity)
    return data


def is_text_face(family: dict, rules: dict) -> bool:
    # Icons and wireframe placeholders can map and shape entire alphabets.
    return family["category"] != "Icons" and family["face_id"] not in rules["placeholder_faces"]


def gaps(text: str, points: set[int]) -> list[str]:
    return [f"U+{n:04X}" for n in dict.fromkeys(map(ord, text)) if n not in points]


def grade(passed: bool, repertoire: str, missing: list[str], review: dict | None) -> str:
    if not passed:
        return "partial"
    if review and not missing:
        return "human-reviewed"
    if repertoire and not missing:
        return "orthography-verified"
    return "sample-verified"


def specimens(raw: bytes, chars: list[int], counts: dict, image: Path, rules: dict) -> dict:
    from fontTools.unicodedata import script
    from PIL import Image, ImageDraw, ImageFont

    points = set(chars)
    font_hash = digest(raw)
    target = image.parent/"specimens"/image.stem
    target.mkdir(parents=True, exist_ok=True)
    font = ImageFont.truetype(io.BytesIO(raw), 120)
    scripts, orthographies, languages = {}, {}, {}
    with tempfile.NamedTemporaryFile() as file:
        file.write(raw)
        file.flush()

        def render(key: str, text: str, tag: str) -> dict:
            result = dict(text=text, missing=gaps(text, points), image=None)
            if not text or result["missing"]:
                return result
            output = subprocess.check_output(["hb-shape", "-O", "json", "--no-glyph-names",
                                              "--language="+tag, file.name, text], timeout=10)
            glyphs = json.loads(output)
            if not glyphs or any(x["g"] == 0 for x in glyphs):
                return result
            left, top, right, bottom = font.getbbox(text, language=tag)
            if not (0 < right-left <= 8500 and 0 < bottom-top <= 640):
                return result
            pic = Image.new("L", (right-left+24, bottom-top+24))
            ImageDraw.Draw(pic).text((12-left,12-top), text, font=font, language=tag, fill=255)
            if not pic.getbbox():
                return result
            path = target/(key+".png")
            pic.save(path, compress_level=1)  # Intermediate, re-encoded after sizing.
            result["image"] = path.relative_to(image.parent).as_posix()
            return result

        for code, count in counts.items():
            if count < 10 or code in ("Zyyy", "Zinh", "Zzzz"):
                continue
            entry = rules["scripts"].get(code, {"tag":"und", "letters":"", "standard":"", "numerals":""})
            samples = {mode: render(code.lower()+"-"+mode, entry[mode], entry["tag"])
                       for mode in ("standard", "letters", "numerals")}
            if not samples["standard"]["image"]:
                letters = [chr(c) for c in chars if chr(c).isalpha() and script(chr(c)) == code]
                samples["partial"] = render(code.lower()+"-partial", "".join(letters[:8]), entry["tag"])
            scripts[code] = dict(letters=count, samples=samples)
        for key, item in rules["languages"].items():
            if not set(scripts).intersection(item["scripts"]):
                continue
            sample = render("lang-"+key, item["text"], item["tag"])
            missing = gaps(item["repertoire"], points)
            passed = bool(sample["image"])
            if passed:
                languages[item["name"]] = item["text"]
            review = next((r for r in rules["reviews"] if r["font_hash"] == font_hash
                           and r["language"] == key), None) if passed and not missing else None
            level = grade(passed, item["repertoire"], missing, review)
            orthographies[key] = dict(sample=sample, level=level, missing=missing, review=review)
    return dict(writing=scripts, orthographies=orthographies, languages=languages)


def named_images(info: dict):
    for code, group in info["writing"].items():
        for mode, sample in group["samples"].items():
            yield "script", code, mode, sample
    for key, item in info["orthographies"].items():
        yield "language", key, "standard", item["sample"]


def images(info: dict):
    for _, _, _, sample in named_images(info):
        yield sample


def normalize(output: Path, results: dict, pool) -> None:
    """Use the same scale for each comparison, without resizing individual faces."""
    from PIL import Image

    groups = defaultdict(list)
    for info in results.values():
        for sample in images(info):
            if sample["image"]:
                path = output/sample["image"]
                with Image.open(path) as pic:
                    groups[path.name].append((path, pic.width, pic.height))

    def tasks():
        for items in groups.values():
            width = max(840, max(w for _, w, _ in items)+40)
            height = max(240, max(h for _, _, h in items)+24)
            for path, w, h in items:
                yield path, w, h, width, height

    # Keep common dimensions across the whole catalog. Each worker owns
    # distinct PNGs. Consume every result so errors abort the release.
    for _ in pool.map(normalize_image, tasks(), chunksize=32):
        pass


def normalize_image(task: tuple) -> None:
    from PIL import Image

    path, w, h, width, height = task
    alpha = Image.new("L", (width, height))
    with Image.open(path) as pic:
        alpha.paste(pic, ((width-w)//2, (height-h)//2))
    alpha.thumbnail((1500, 500), Image.Resampling.LANCZOS)
    # Every pixel uses the same ink. Store coverage in a 4-bit
    # palette instead of repeating four color channels per pixel.
    ink = alpha.point([round(v / 17) for v in range(256)])
    ink.putpalette([28, 27, 25] * 16)
    ink.save(path, bits=4, transparency=bytes(range(0, 256, 17)))
