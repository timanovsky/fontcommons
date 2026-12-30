"""Exercise comparison projections and the complete offline publication contract."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from jsonschema import ValidationError, Draft202012Validator

from checks import build
from checks.catalog import inspection_key, load, ROOT
from checks.contracts import contracts
from checks.indexes import indexes
from checks.sitecheck import validate
from checks.writing import gaps, grade, registry


class WritingTests(unittest.TestCase):
    def test_evidence(self):
        points = set(map(ord, "ѢѣІіѲѳ"))
        missing = gaps("ѢѣІіѲѳѴѵ", points)
        self.assertEqual(missing, ["U+0474","U+0475"])
        self.assertEqual(grade(False,"a",[],None), "partial")
        self.assertEqual(grade(True,"",[],None), "sample-verified")
        self.assertEqual(grade(True,"a",missing,{"reviewer":"example"}), "sample-verified")
        self.assertEqual(grade(True,"a",[],None), "orthography-verified")
        self.assertEqual(grade(True,"a",[],{"reviewer":"example"}), "human-reviewed")
        self.assertIn("Ѵ", registry()["languages"]["ru-historical"]["repertoire"])

    def test_schema_rejects_bad_samples(self):
        check = Draft202012Validator(contracts()["script"]["properties"]["script"]
                  ["properties"]["families"]["items"]["properties"]["samples"])
        sample = dict(text="ok", missing=[], image="specimens/amiri/arab-standard.png")
        group = dict(standard=sample, letters=sample, numerals=sample)
        check.validate(group)
        for bad in ("../font.ttf", "https://example.org/font.png", "specimens/amiri/bad.svg"):
            with self.assertRaises(ValidationError):
                check.validate(group | {"letters":sample | {"image":bad}})

    def test_unregistered_script(self):
        info = dict(writing={"Brai":{"letters":10,"samples":{"standard":{"image":None}}}},
                    orthographies={})
        result = indexes([dict(id="example", terms={"open":True}, info=info)], registry())
        self.assertEqual(result["scripts"]["Brai"]["verified"],0)

    def test_verified_snapshot_and_withdrawal(self):
        families, downloads, licenses = load()
        now = int(time.time())
        amiri = downloads["amiri"]
        rules = registry()
        sample = dict(text=rules["scripts"]["Arab"]["standard"], missing=[],
                      image="specimens/amiri/arab-standard.png")
        missing = dict(text="missing", missing=["U+0030"], image=None)
        info = dict(checked=now, font_hash=amiri["sha256"], notice=amiri["notice_sha256"],
                    host="example.com", media="font/ttf", status=200, copyright="", size=100,
                    characters=12, scripts=["Arabic"], axes={}, ranges=[[1,12]], fsType=0,
                    embedded_name="Test", version="1", style="Regular", languages={},
                    writing={"Arab":dict(letters=12, samples=dict(standard=sample, letters=missing, numerals=missing))},
                    orthographies={"ar":dict(sample=missing, missing=[], level="partial", review=None)})
        report = dict(preview=False, engine="ClamAV fixture", shaping="test", commit="fixture", at=now,
                      records=inspection_key(families, downloads, licenses), results={"amiri":info})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root/"site").symlink_to(ROOT/"site")
            (root/"catalog").mkdir()
            (root/"catalog/blocked.json").write_text("[]")
            (root/"catalog/featured.json").write_text("[]")
            folder = root/".work/results"
            asset = folder/sample["image"]
            asset.parent.mkdir(parents=True)
            asset.write_bytes(b"fixture")
            (folder/"amiri.png").write_bytes(b"fixture")
            (folder/"report.json").write_text(json.dumps(report))
            out = root/"dist"
            with patch.object(build,"ROOT",root):
                build.main()
                validate(out)
                index = out/"v1/scripts/arab.json"
                self.assertTrue(index.exists())
                self.assertTrue((out/"scripts/arab/index.html").exists())
                self.assertIn("Arab", (out/"v1/specimens.json").read_text())
                (out/"v1"/sample["image"]).write_bytes(b"change")
                with self.assertRaisesRegex(ValueError, "Checksum"):
                    validate(out)
                (root/"catalog/blocked.json").write_text(json.dumps([amiri["sha256"]]))
                build.main()
                validate(out)
                self.assertFalse(index.exists())
                self.assertFalse((out/"v1"/sample["image"]).exists())
                self.assertFalse((out/"scripts/arab/index.html").exists())
                self.assertFalse((out/"languages/ar/index.html").exists())
