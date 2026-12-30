import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from checks.candidate import compare_history, import_records
from checks.health import check
from checks.catalog import ROOT
from checks.revisions import histories
from checks.contracts import contracts
from jsonschema import Draft202012Validator


class ReleaseTests(unittest.TestCase):
    def test_history(self):
        validate = Draft202012Validator(contracts()["revision"]).validate
        history = histories(ROOT/"catalog/revisions")
        for versions in history.values():
            for row in versions:
                validate(row)
        self.assertIn("Peter Wiegel",history["f-yqgm4thg"][-1]["family"]["credit"])

    def test_review_requires_exact_additions(self):
        with TemporaryDirectory() as tmp:
            base, added, proposed = (Path(tmp)/n for n in ("base","added","proposed"))
            for path in (base, added, proposed):
                path.mkdir()
            (base/"old.json").write_text("old")
            (proposed/"old.json").write_text("old")
            (added/"new.json").write_text("new")
            with self.assertRaises(ValueError):
                compare_history(base,added,proposed)
            (proposed/"new.json").write_text("new")
            compare_history(base,added,proposed)
            (proposed/"old.json").write_text("bad")
            with self.assertRaises(ValueError):
                compare_history(base,added,proposed)

    def test_removal(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp)
            for name in ("families","downloads"):
                (source/"catalog"/name).mkdir(parents=True)
            with patch("checks.candidate.ROOT",source), patch("checks.candidate.load",
                    side_effect=[({}, {}, {}),({"removed":{}},{},{})]):
                with self.assertRaisesRegex(ValueError,"removed"):
                    import_records(source)

    def test_health(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("families","downloads"):
                (root/"catalog"/name).mkdir(parents=True)
            (root/"catalog/blocked.json").write_text("[]")
            family = dict(name="Family", download="p", publisher="Source", license="L", credit="", member="A.ttf")
            entry = dict(sha256="hash", url="url", notice="terms", notice_sha256="notice", members={"A.ttf":"face"})
            terms = {"id":"L"}
            (root/"catalog/licenses").mkdir()
            (root/"catalog/licenses/l.json").write_text(json.dumps(terms))
            (root/"catalog/families/f.json").write_text(json.dumps(family))
            (root/"catalog/downloads/p.json").write_text(json.dumps(entry))
            meta = dict(preview=False,commit="one",policy="p",generated=0,expires=48*3600)
            row = dict(id="f", family=family, file=dict(entry, publisher="Source"),
                       terms=terms, info=dict(font_hash="face", notice="notice"))
            (root/"restricted.json").write_text(json.dumps(dict(meta,families=[])))
            for invalid in ([row, row], [dict(row, terms={})],
                            [dict(row, info=dict(font_hash="hash", notice="notice"))],
                            [dict(row, info=dict(font_hash="face", notice="old"))]):
                (root/"catalog.json").write_text(json.dumps(dict(meta,families=invalid)))
                with self.assertRaises(ValueError):
                    check(root,3600)
            (root/"catalog.json").write_text(json.dumps(dict(meta,families=[row])))
            check(root,3600)
            with self.assertRaises(ValueError):
                check(root,31*3600)
            (root/"catalog/blocked.json").write_text('["hash"]')
            with self.assertRaises(ValueError):
                check(root,3600)
