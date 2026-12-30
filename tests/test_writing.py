"""Exercise comparison projections and the complete offline publication contract."""
import os
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from jsonschema import ValidationError, Draft202012Validator

from checks import build
from checks.browse import deltas, listing
from checks.catalog import inspection_key, load, ROOT
from checks.contracts import contracts
from checks.indexes import indexes
from checks.scan import script_counts
from checks.sitecheck import validate
from checks.revisions import pin
from checks.writing import gaps, grade, registry


class WritingTests(unittest.TestCase):
    def test_analytics_is_limited_to_production_pages(self):
        from jinja2 import Environment, FileSystemLoader, StrictUndefined
        template = Environment(loader=FileSystemLoader(ROOT/"site"), undefined=StrictUndefined,
                               autoescape=True).get_template("base.html")
        for canonical, preview, active, enabled in [
            ("https://fontcommons.org/", False, "index", True),
            ("https://fontcommons.org/f-mv68490v/", False, "family", True),
            ("https://fontcommons.org/", True, "index", False),
            ("https://fontcommons.org/404.html", False, "missing", False),
            (build.PROJECT_URL, False, "index", False),
        ]:
            with self.subTest(canonical=canonical, preview=preview, active=active):
                html = template.render(root="", title="Test", repo="", fonts=[], resource=None,
                                       canonical=canonical, active=active,
                                       meta={"preview":preview, "expires":123})
                self.assertEqual(html.count('data-analytics-token='), int(enabled))
                self.assertEqual("https://static.cloudflareinsights.com/beacon.min.js" in html, enabled)
                self.assertEqual("connect-src https://cloudflareinsights.com/cdn-cgi/rum" in html, enabled)
                self.assertEqual("connect-src 'none'" in html, not enabled)
                self.assertNotIn("unsafe-inline", html)

    def test_character_deltas(self):
        self.assertEqual(deltas([]), [])
        self.assertEqual(deltas([[0, 2], [5, 5], [0x10ffff, 0x10ffff]]),
                         [0, 2, 2, 0, 0x10ffff-6, 0])
        for ranges in ([[4, 3]], [[3, 4], [4, 5]], [[0, 0x110000]]):
            with self.assertRaises(ValueError):
                deltas(ranges)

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
        sample = dict(text="ok", missing=[], image="specimens/f-mv68490v/arab-standard.png")
        group = dict(standard=sample, letters=sample, numerals=sample)
        check.validate(group)
        for bad in ("../font.ttf", "https://example.org/font.png", "specimens/f-mv68490v/bad.svg"):
            with self.assertRaises(ValidationError):
                check.validate(group | {"letters":sample | {"image":bad}})

    def test_browse_requires_a_rendered_standard_for_registered_scripts(self):
        rules = registry()
        row = json.loads((ROOT/"catalog/revisions/f-2vrx49fz@1.json").read_bytes())
        row["availability"] = "verified"
        partial = dict(text="ЁЅІЇЈАВЕ", image="cyrl-partial.png")
        standard = dict(text=rules["scripts"]["Cyrl"]["standard"], image=None)
        latin = dict(text=rules["scripts"]["Latn"]["standard"], image="latn-standard.png")
        row["info"].update(orthographies={}, writing={
            "Cyrl": dict(letters=40, samples=dict(standard=standard, partial=partial)),
            "Latn": dict(letters=100, samples=dict(standard=latin)),
        })
        views = indexes([row], rules)
        card = listing(row, 0, views, {}, rules)
        self.assertNotIn("Cyrillic", card["variants"])
        self.assertEqual(card["script"], ["Latin"])
        self.assertEqual(card["variants"]["Latin"], [latin["image"], latin["text"]])
        self.assertEqual(views["scripts"]["Cyrl"]["families"][0]["samples"]["partial"], partial)

    def test_unregistered_script(self):
        rules = registry()
        row = json.loads((ROOT/"catalog/revisions/f-2vrx49fz@1.json").read_bytes())
        row["availability"] = "verified"
        samples = dict(standard=dict(image=None), partial=dict(image="brai-partial.png", text="⠁⠃"))
        row["info"].update(writing={"Brai":dict(letters=10, samples=samples)}, orthographies={})
        views = indexes([row], rules)
        self.assertEqual(views["scripts"]["Brai"]["verified"], 0)
        self.assertEqual(listing(row, 0, views, {}, rules)["variants"]["Braille"],
                         ["brai-partial.png", "⠁⠃"])

    def test_placeholder_faces_do_not_supply_text_evidence(self):
        rules = registry()
        chars = list(map(ord, "КнигаисловABCDEFGHIJ"))
        for key in ("f-ywjfchjs", "f-ggrmyhkd", "f-ny22jetn"):
            with self.subTest(key=key):
                row = json.loads((ROOT/f"catalog/revisions/{key}@1.json").read_bytes())
                family = row["family"]
                self.assertEqual(rules["placeholder_faces"][family["face_id"]], family["name"])
                self.assertFalse(script_counts(chars, family, rules))
                row["availability"] = "verified"
                row["info"].update(writing={}, orthographies={}, languages={})
                card = listing(row, 0, {}, {}, rules)
                self.assertFalse(card["textFace"])
                self.assertEqual(card["specimen"], family["specimen"])
        ordinary = dict(category="Display", face_id="a-00000000")
        self.assertEqual(script_counts(chars, ordinary, rules), {"Cyrl":10, "Latn":10})
        self.assertFalse(script_counts(chars, dict(ordinary, category="Icons"), rules))

    @patch.dict(os.environ, PUBLIC_REPO="false", SITE_URL="", REPORT_EMAIL="")
    def test_verified_snapshot_and_withdrawal(self):
        families, downloads, licenses = load()
        now = int(time.time())
        amiri = downloads["p-ybp1269d"]
        rules = registry()
        sample = dict(text=rules["scripts"]["Arab"]["standard"], missing=[],
                      image="specimens/f-mv68490v/arab-standard.png")
        missing = dict(text="missing", missing=["U+0030"], image=None)
        info = dict(checked=now, font_hash=amiri["sha256"], notice=amiri["notice_sha256"],
                    host="example.com", media="font/ttf", status=200, copyright="", size=100,
                    characters=12, scripts=["Arabic"], axes={}, ranges=[[1,12]], fsType=0,
                    embedded_name="Test", version="1", style="Regular", languages={},
                    writing={"Arab":dict(letters=12, samples=dict(standard=sample, letters=missing, numerals=missing))},
                    orthographies={"ar":dict(sample=missing, missing=[], level="partial", review=None)})
        report = dict(preview=False, engine="ClamAV fixture", shaping="test", commit="fixture", at=now,
                      oldest_reused=now-3600,
                      records=inspection_key(families, downloads, licenses), results={"f-mv68490v":info})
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
            (folder/"f-mv68490v.png").write_bytes(b"fixture")
            (folder/"report.json").write_text(json.dumps(report))
            out = root/"dist"
            folder = root/"catalog/revisions"
            record = build.assemble(report,False,now)[0]
            pin(record, [], folder)
            with patch.object(build,"ROOT",root):
                build.main()
                validate(out,folder)
                page = (out/"f-mv68490v/index.html").read_text()
                self.assertLess(page.index("not legal advice"), page.index("Download TTF"))
                self.assertIn("Last successful download check", page)
                self.assertNotIn("Last successful inspection", page)
                self.assertIn("no automatic expiry", (out/"about/index.html").read_text())
                self.assertNotIn("data-expires", page)
                self.assertIn('Last checked at', page)
                self.assertIn('<a class="btn live" href="'+amiri["url"],page)
                self.assertNotIn(build.REPO,page)
                self.assertRegex((out/"404.html").read_text(), r'/fontcommons/assets/main\.[a-f0-9]{16}\.css')
                home = (out/"index.html").read_text()
                self.assertIn('Private server rendering', home)
                self.assertNotIn('data-ranges=', home)
                coverage = next((out/"assets").glob("coverage.*.js"))
                self.assertIn(f'data-coverage="assets/{coverage.name}"', home)
                self.assertNotIn(f'src="assets/{coverage.name}"', home)
                coverage.write_text("window.fontCoverage={};")
                with self.assertRaisesRegex(ValueError, "fingerprint"):
                    validate(out, folder)
                with patch.dict(os.environ, SITE_URL="https://fontcommons.org", PUBLIC_REPO="true"):
                    build.main()
                    validate(out,folder)
                    self.assertIn(build.REPO+"/issues/new", (out/"index.html").read_text())
                    self.assertIn('href="/index.html"', (out/"404.html").read_text())
                    self.assertIn('https://fontcommons.org/f-mv68490v/', (out/"sitemap.txt").read_text())
                    self.assertIn('/security/advisories/new', (out/"about/index.html").read_text())
                with patch.dict(os.environ, REPORT_EMAIL="contact@example.org"):
                    build.main()
                    validate(out,folder)
                    self.assertIn("mailto:contact@example.org", (out/"about/index.html").read_text())
                build.main()
                current = out/"v1/f-mv68490v.json"
                frozen = out/"v1/f-mv68490v@1.json"
                directory = json.loads((out/"v1/index.json").read_bytes())["families"]
                self.assertEqual(len(directory), 1)
                entry = directory[0]
                self.assertEqual(entry["script_samples"],["Arab"])
                self.assertEqual(entry["language_samples"],[])
                self.assertEqual(out/"v1"/entry["metadata"],current)
                guide = (out/"llms.txt").read_text()
                self.assertIn("no automatic expiry", guide)
                self.assertIn("last_verified", guide)
                self.assertNotIn("Require verified for a fresh download check", guide)
                self.assertIn(build.PROJECT_URL+"v1/index.json",guide)
                self.assertIn("font_sha256/"+info["font_hash"]+"/entity.json",guide)
                self.assertIn('rel="alternate" type="application/json" href="../v1/f-mv68490v.json"',page)
                snapshot = frozen.read_bytes()
                self.assertEqual(json.loads(current.read_bytes())["record"]["revision"],1)
                self.assertIsNone(json.loads(current.read_bytes())["expires"])
                self.assertNotIn("url", json.loads(snapshot)["file"])
                self.assertTrue((out/"f-mv68490v@1/index.html").is_file())
                index = out/"v1/scripts/arab.json"
                self.assertTrue(index.exists())
                self.assertTrue((out/"scripts/arab/index.html").exists())
                self.assertIn("Arab", (out/"v1/specimens.json").read_text())
                (out/"v1"/sample["image"]).write_bytes(b"change")
                with self.assertRaisesRegex(ValueError, "Checksum"):
                    validate(out,folder)
                # Roll a real build forward through a network outage. Only the
                # snapshot timestamp advances, never the original download date.
                prior = root/".work/previous"
                prior.mkdir()
                state = json.loads((root/".work/next/last-verified.json").read_bytes())
                last = now - 50 * 86400
                state["families"]["f-mv68490v"]["checked"] = last
                (prior/"last-verified.json").write_text(json.dumps(state))
                outage = dict(report, results={}, oldest_reused=None, unavailable=["p-ybp1269d"])
                (root/".work/results/report.json").write_text(json.dumps(outage))
                build.main()
                validate(out, folder)
                row = json.loads(current.read_bytes())["record"]
                self.assertEqual(row["availability"], "warning")
                self.assertEqual(row["info"]["checked"], last)
                self.assertEqual(row["file"]["url"], amiri["url"])
                self.assertIsNone(json.loads(current.read_bytes())["expires"])
                page = (out/"f-mv68490v/index.html").read_text()
                self.assertIn("over 7 weeks", page)
                self.assertIn(amiri["url"], page)
                self.assertIn("warning", (out/"v1/catalog.csv").read_text())
                self.assertEqual(json.loads((out/"v1/index.json").read_bytes())["families"][0]["last_verified"], last)
                (root/"catalog/blocked.json").write_text(json.dumps([amiri["sha256"]]))
                build.main()
                validate(out,folder)
                self.assertEqual(snapshot, frozen.read_bytes())
                self.assertEqual(json.loads(current.read_bytes())["status"],"unavailable")
                self.assertIsNone(json.loads((out/"v1/f-mv68490v/history.json").read_bytes())["current"])
                self.assertFalse((out/"f-mv68490v/index.html").exists())
                self.assertEqual(json.loads((out/"v1/index.json").read_bytes())["families"], [])
                self.assertNotIn("f-mv68490v", (out/"llms.txt").read_text())
                self.assertFalse(index.exists())
                self.assertFalse((out/"v1"/sample["image"]).exists())
                self.assertFalse((out/"scripts/arab/index.html").exists())
                self.assertFalse((out/"languages/ar/index.html").exists())
