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
    def test_unavailable_ledger_fails_closed_until_retention_ends(self):
        from checks.restore import restore
        from datetime import datetime, timezone, timedelta
        from subprocess import CalledProcessError
        with TemporaryDirectory() as tmp, patch("checks.restore.ROOT", Path(tmp)), \
                patch("checks.restore.subprocess.check_output") as api, \
                patch("checks.restore.download", side_effect=CalledProcessError(1, "gh")):
            for days in (1, 93):
                created = datetime.now(timezone.utc) - timedelta(days=days)
                run = dict(id=1, head_branch="main", event="workflow_dispatch", created_at=created.isoformat())
                api.return_value = json.dumps({"workflow_runs":[run]})
                if days == 1:
                    with self.assertRaises(CalledProcessError):
                        restore(False)
                else:
                    restore(False)
                    self.assertFalse((Path(tmp)/"last-verified.json").exists())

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

    def test_partial_inspection_cannot_publish(self):
        from checks.build import assemble
        with patch("checks.build.load", return_value=({}, {}, {})):
            with self.assertRaisesRegex(ValueError, "partial"):
                assemble({"partial": True}, False, 1)

    def test_review_selects_shared_package_once(self):
        from checks.catalog import review_packages
        families = {key: {"download": pkg} for key, pkg in
                    [("a","shared"), ("b","shared"), ("c","other")]}
        with TemporaryDirectory() as folder:
            changed = Path(folder)/"changed.json"
            changed.write_text('["a","b"]')
            self.assertEqual(review_packages(families, changed), {"shared"})
            changed.write_text('[]')
            with self.assertRaises(ValueError):
                review_packages(families, changed)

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
            meta = dict(preview=False,commit="one",policy="p",generated=0,expires=None)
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
            check(root, 120*86400)  # Age alone cannot retire an explicit release.
            with self.assertRaises(ValueError):
                check(root, -1)
            (root/"catalog/blocked.json").write_text('["hash"]')
            with self.assertRaises(ValueError):
                check(root,3600)
