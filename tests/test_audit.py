import unittest

from checks.audit import audit, validate_snapshot


class ReleaseAuditTests(unittest.TestCase):
    def test_checked_in_release(self):
        result = audit()
        self.assertEqual(result["families"], sum(result["families_by_license"].values()))
        self.assertGreaterEqual(result["families"], result["downloads"])

    def test_bad_evidence(self):
        info = dict(characters=2, ranges=[[65, 66]], scripts=[], languages={}, size=8, axes={})
        row = dict(id="family", file={"bytes":8}, info=info,
                   family={"specimen":"AB", "category":"Icons"})
        validate_snapshot(row)
        packaged = dict(bytes=8, notice_sha256="terms", members={"dir/LICENSE.txt":"terms"})
        validate_snapshot(row | {"file": packaged})
        with self.assertRaisesRegex(ValueError, "pinned notice"):
            validate_snapshot(row | {"file": packaged | {"notice_sha256":"other"}})
        for change in (dict(ranges=[[65, 65], [65, 65]]), dict(characters=1),
                       dict(ranges=[[66, 67]]), dict(scripts=["Latin"]),
                       dict(size=9), dict(axes={"wght":[200, 100, 900]})):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_snapshot(row | {"info":info | change})
