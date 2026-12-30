import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from checks.catalog import ROOT, id_pattern, mint
from checks.revisions import archived, histories, pin


class RevisionTests(unittest.TestCase):
    def test_lookup_links(self):
        key = "f-mv68490v"
        row = histories(ROOT/"catalog/revisions")[key][0]
        template = Environment(loader=FileSystemLoader(ROOT/"site"), undefined=StrictUndefined,
                               autoescape=True).get_template("lookup.html")
        for current in (1, 2, None):
            with self.subTest(current=current):
                html = template.render(
                    lookup={"matches":[row], "font_sha256":row["info"]["font_hash"]},
                    by_id={key:{"revision":current}} if current else {},
                    root="../../../", title="Lookup", active="lookup", repo="", fonts=[],
                    meta={"preview":False, "expires":123})
                self.assertIn('href="entity.json"', html)
                self.assertEqual(f'href="../../../{key}@1/index.html">Matching revision 1' in html,
                                 current != 1)
                self.assertEqual(f'href="../../../{key}/index.html">' in html, current is not None)
                if current:
                    self.assertIn(f"Current listing (revision {current})", html)
                else:
                    self.assertIn("Current listing unavailable", html)

        html = template.render(
            lookup={"matches":[row,row | {"revision":2}], "font_sha256":row["info"]["font_hash"]},
            by_id={key:{"revision":2}}, root="../../../", title="Lookup", active="lookup",
            repo="", fonts=[], meta={"preview":False, "expires":123})
        self.assertEqual(html.count("Current listing"), 1)
        self.assertIn("Matching revision 1",html)
        self.assertNotIn("Matching revision 2",html)

    def test_generator_cli(self):
        output = subprocess.check_output([sys.executable, "-m", "checks.catalog",
                                          "--new", "f", "a", "p", "l", "f"], cwd=ROOT, text=True)
        values = output.splitlines()
        self.assertEqual(len(set(values)), 5)
        for key, prefix in zip(values, "faplf", strict=True):
            self.assertRegex(key, "^"+id_pattern(prefix)+"$")

    def test_collision(self):
        used = {"f-00000000"}
        with patch("checks.catalog.secrets.choice", side_effect="0000000011111111"):
            self.assertEqual(mint("f", used), "f-11111111")
            self.assertIn("f-11111111", used)
        for bad in ("f-abcdefgi", "f-1234567u", "f.12345678", "F-12345678", "f-abcdefg"):
            self.assertNotRegex(bad, "^"+id_pattern("f")+"$")

    def test_shared_package_uses_member_hash(self):
        data = histories(ROOT/"catalog/revisions")
        docs = archived(data, set(data))
        for key in ("f-7ad062ej","f-nz6b5qk3"):
            row = data[key][0]
            self.assertNotIn("font_sha256/"+row["file"]["sha256"]+"/entity", docs)
            index = docs["font_sha256/"+row["info"]["font_hash"]+"/entity"]
            self.assertIn(row,index["matches"])

    def test_material_revision(self):
        key = "f-mv68490v"
        first = json.loads((ROOT/f"catalog/revisions/{key}@1.json").read_text())
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pin(first, [], root)
            raw = (root/f"{key}@1.json").read_bytes()
            rescan = first | {"info":first["info"] | {"checked":999}}
            pin(rescan, histories(root)[key], root)
            self.assertEqual(len(histories(root)[key]), 1)
            correction = rescan | {"family":first["family"] | {"designer":"Corrected"}}
            pin(correction, histories(root)[key], root)
            docs = archived(histories(root), {key})
            self.assertEqual(docs[key+"/history"]["revisions"], [1,2])
            lookup = docs["font_sha256/"+first["info"]["font_hash"]+"/entity"]
            self.assertEqual([r["revision"] for r in lookup["matches"]], [1,2])
            self.assertEqual(docs[key+"@2"]["family"]["designer"], "Corrected")
            self.assertEqual(raw, (root/f"{key}@1.json").read_bytes())
            (root/f"{key}@2.json").rename(root/f"{key}@3.json")
            with self.assertRaises(ValueError):
                histories(root)
