import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from checks.catalog import ROOT, digest, google_source, read
from checks.fetch import verify
from checks.indexes import google_coverage
from checks.writing import normalize


class GoogleImportTests(unittest.TestCase):
    def test_source_policy(self):
        policy = read(ROOT/"catalog/sources.json")["Google Fonts"]
        for license_id, (area, notice) in policy["directories"].items():
            folder = area + "/example"
            root = policy["prefix"] + folder + "/"
            family = dict(name="Example", license=license_id, source=policy["project"]+folder)
            file = dict(url=root+"Example.ttf", notice=root+notice)
            self.assertEqual(google_source(family, file, policy)["license"], license_id)
            for invalid in [dict(notice=root+"other.txt"), dict(url=root+"sub/Example.ttf"),
                            dict(url=policy["prefix"]+"other/Example.ttf")]:
                with self.assertRaises(ValueError):
                    google_source(family, file | invalid, policy)
        family = dict(name="Uchen", license="OFL-1.1", source=policy["project"]+"ofl/uchen")
        with self.assertRaisesRegex(ValueError, "OFL version"):
            google_source(family, {}, policy)

    @patch("checks.fetch.fetch")
    def test_manifest_must_list_the_pinned_file(self, fetch):
        policy = read(ROOT/"catalog/sources.json")["Google Fonts"]
        name = "PT Serif"
        url = policy["manifests"][name]["url"]
        family = dict(name=name, license="OFL-1.1", source="https://fonts.google.com/specimen/PT+Serif")
        file = dict(url=url, notice="https://fonts.google.com/download/list?family=PT+Serif",
                    bytes=4, sha256=digest(b"font"), notice_sha256="")
        google_source(family, file, policy)
        with self.assertRaises(ValueError):
            google_source(family, file | dict(url=url+"x"), policy)
        for ref in (url, url+"x"):
            raw = b")]}'\n" + json.dumps({"manifest":{"fileRefs":[{"url":ref}]}}).encode()
            file["notice_sha256"] = digest(raw)
            fetch.side_effect = [(b"font", "fonts.gstatic.com", "font/ttf"), (raw, "", "")]
            if ref == url:
                self.assertEqual(verify(file, policy)[0], b"font")
            else:
                with self.assertRaisesRegex(ValueError, "removed"):
                    verify(file, policy)

    def test_upstream_coverage_is_separate_from_active_downloads(self):
        report = google_coverage([])
        self.assertGreaterEqual(len(report["families"]), 1961)
        self.assertTrue(all(r["status"] == "withheld" for r in report["families"]))
        family = report["families"][0]
        current = google_coverage([dict(id=family["id"], family={"name":family["name"]})])
        self.assertEqual(current["families"][0]["status"], "verified")
        self.assertIsNone(current["families"][0]["reason"])

    def test_compact_specimen_keeps_transparency_and_ink(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            mask = Image.new("L", (16,16), 255)
            mask.save(root/"latn-standard.png")
            sample = {"image":"latn-standard.png"}
            info = dict(writing={"Latn":{"samples":{"standard":sample}}}, orthographies={})
            from concurrent.futures import ProcessPoolExecutor
            with ProcessPoolExecutor(max_workers=2) as pool:
                normalize(root, {"test":info}, pool)
            with Image.open(root/sample["image"]) as img:
                rgba = img.convert("RGBA")
                self.assertEqual(rgba.getpixel((420,120)), (28,27,25,255))
                self.assertEqual(rgba.getpixel((0,0))[3], 0)
