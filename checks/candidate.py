"""Copy regular JSON data only. Never run code from the candidate checkout."""
import json
import re
import shutil
from pathlib import Path
from checks.catalog import ROOT, load, read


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
    (ROOT/".work").mkdir(exist_ok=True)
    (ROOT/".work/changed.json").write_text(json.dumps(changed))
    for folder in ("families","downloads"):
        target = ROOT/"catalog"/folder
        for file in target.glob("*.json"):
            file.unlink()
        shutil.copytree(data/folder,target,dirs_exist_ok=True)


if __name__ == "__main__":
    import_records(ROOT/"candidate")
