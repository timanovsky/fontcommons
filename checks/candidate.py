"""Copy regular JSON data only. Never run code from the candidate checkout."""
import json
import re
import shutil
from pathlib import Path
from checks.catalog import ROOT, load, read
from checks.revisions import histories, pin
from tempfile import TemporaryDirectory


def import_records(source: Path) -> None:
    if source.is_symlink() or (source/"catalog").is_symlink():
        raise ValueError("Invalid checkout")
    data = source/"catalog"
    for folder in ("families", "downloads"):
        place = data / folder
        if place.is_symlink() or len(list(place.iterdir())) > 5000:
            raise ValueError("Invalid directory")
        for file in place.iterdir():
            if not re.fullmatch("[a-z0-9-]+[.]json", file.name) or not file.is_file():
                raise ValueError("Only regular JSON records are accepted")
            read(file)
    families, downloads, _ = load(data)
    previous, old, _ = load()
    changed = [k for k, family in families.items()
               if family != previous.get(k) or downloads[family["download"]] != old.get(family["download"])]
    removed = sorted(previous.keys() - families.keys())
    if removed:
        raise ValueError("Family removals require a separate maintainer withdrawal: " + ", ".join(removed))
    (ROOT/".work").mkdir(exist_ok=True)
    (ROOT/".work/changed.json").write_text(json.dumps(changed))
    print(f"Changed families: {len(changed)}")
    for folder in ("families","downloads"):
        target = ROOT/"catalog"/folder
        for file in target.glob("*.json"):
            file.unlink()
        shutil.copytree(data/folder,target,dirs_exist_ok=True)


def verify_revisions(source: Path) -> None:
    """Compare proposed additions with the trusted scan. Never execute PR code."""
    proposed = source/"catalog/revisions"
    if proposed.is_symlink() or not proposed.is_dir():
        raise ValueError("Missing or unsafe proposed history")
    base = histories(ROOT/"catalog/revisions")
    changed = read(ROOT/".work/changed.json")
    if not changed:
        with TemporaryDirectory() as name:
            compare_history(ROOT/"catalog/revisions", Path(name), proposed)
        return
    report = json.loads((ROOT/".work/results/report.json").read_bytes())
    families, downloads, licenses = load()
    with TemporaryDirectory() as name:
        folder = Path(name)
        for key in changed:
            family = families[key]
            pin(dict(id=key, family=family, file=downloads[family["download"]],
                     terms=licenses[family["license"]], info=report["results"][key]),
                base.get(key, []), folder)
        compare_history(ROOT/"catalog/revisions", folder, proposed)


def compare_history(base: Path, additions: Path, proposed: Path) -> None:
    expected = {file.name:file for directory in (base, additions) for file in directory.iterdir()}
    if expected.keys() != {file.name for file in proposed.iterdir()}:
        raise ValueError("Proposed revision list differs from verified changes")
    for name, original in expected.items():
        candidate = proposed/name
        if (candidate.is_symlink() or not candidate.is_file() or
                original.stat().st_size != candidate.stat().st_size or
                original.read_bytes() != candidate.read_bytes()):
            raise ValueError("Unexpected revision data for "+name)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--revisions", action="store_true")
    if parser.parse_args().revisions:
        verify_revisions(ROOT/"candidate")
    else:
        import_records(ROOT/"candidate")
