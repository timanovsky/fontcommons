from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

from checks import cache, fetch, restore, scan


class CacheTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root/".work/results"
        self.output.mkdir(parents=True)
        (self.root/"catalog").mkdir()
        self.blocks = self.root/"catalog/blocked.json"
        self.blocks.write_text("[]")
        (self.root/"catalog/sources.json").write_text('{"Example":{}}')
        base = "https://raw.githubusercontent.com/pub/fonts/" + "a"*40 + "/"
        item = dict(url=base+"file", notice=base+"license", sha256="font", bytes=4,
                    notice_sha256="terms", publisher="Example", format="ttf")
        self.downloads = {"p":item, "other":dict(item, sha256="other", notice="https://example.org/terms")}
        self.families = {"f":dict(download="p", license="L"), "g":dict(download="other", license="L")}
        self.licenses = {"L":{"name":"license"}}
        for module in (cache, fetch, scan):
            self.enterContext(patch.object(module, "ROOT", self.root))
            self.enterContext(patch.object(module, "load", return_value=(self.families, self.downloads, self.licenses)))
        self.version = self.enterContext(patch.object(cache, "verifier", return_value="version"))
        self.results = {}
        for slug, family in self.families.items():
            path = f"specimens/{slug}/latn-standard.png"
            (self.output/path).parent.mkdir(parents=True)
            Image.new("L", (24, 18), 255).save(self.output/path)
            Image.new("L", (3, 4), 255).save(self.output/(slug+".png"))
            entry = self.downloads[family["download"]]
            self.results[slug] = dict(checked=100, status=200, font_hash=entry["sha256"], notice="terms",
                                      writing={"Latn":{"samples":{"standard":{"image":path}}}}, orthographies={})
        self.path = self.output/"packages.zip"
        self.save()

    def save(self):
        cache.save(self.output, "main", self.downloads, cache.group(self.families, self.downloads),
                   self.licenses, self.results, {})

    def hits(self, now=101):
        return cache.restore(self.path, self.output, now)

    def test_review_fetches_and_inspects_only_changed_packages(self):
        (self.root/".work/changed.json").write_text('["g"]')
        with patch.object(fetch, "verify", return_value=(b"data", {"checked": 100})) as verify:
            fetch.main(review=True)
        verify.assert_called_once_with(self.downloads["other"], {})
        with patch.object(scan, "ProcessPoolExecutor", ThreadPoolExecutor), \
                patch.object(scan, "scanner_version", return_value="ClamAV fixture"), \
                patch.object(scan.subprocess, "check_output", return_value="HarfBuzz fixture"), \
                patch.object(scan, "scan_one", return_value=("other", {"g":self.results["g"]}, None)) as inspect:
            scan.scan(False, review=True)
        self.assertEqual(inspect.call_count, 1)
        self.assertEqual(inspect.call_args.args[0][0], "other")
        report = json.loads((self.output/"report.json").read_bytes())
        self.assertTrue(report["partial"])
        self.assertEqual(list(report["results"]), ["g"])

    def test_expiry_and_policy(self):
        self.assertEqual(set(self.hits()), {"p", "other"})
        self.assertFalse(self.hits(99))
        self.assertFalse(self.hits(100 + cache.MAX_AGE))
        self.version.return_value = "new signatures"
        self.assertFalse(self.hits())
        self.version.return_value = "version"
        self.licenses["L"]["name"] = "changed"
        self.assertFalse(self.hits())

    def test_only_matching_complete_packages(self):
        self.blocks.write_text('["font"]')
        self.assertEqual(set(self.hits()), {"other"})
        self.blocks.write_text("[]")
        with patch.dict(self.families["f"], specimen="new"):
            self.assertEqual(set(self.hits()), {"other"})
        with patch.dict(self.downloads["p"], notice_sha256="new"):
            self.assertEqual(set(self.hits()), {"other"})
        with patch.dict(self.families, second=dict(download="p", license="L", member="extra.ttf")):
            self.save()
            self.assertEqual(set(self.hits()), {"other"})
        self.results["g"]["font_hash"] = "wrong"
        self.save()
        self.assertEqual(set(self.hits()), {"p"})

    def test_missing_specimen_is_a_miss(self):
        damaged = self.output/"missing.zip"
        with ZipFile(self.path) as src, ZipFile(damaged, "w") as dst:
            for name in src.namelist():
                if name != "specimens/f/latn-standard.png":
                    dst.writestr(name, src.read(name))
        self.assertEqual(set(cache.restore(damaged, self.output, 101)), {"other"})

    def test_restore_only_matching_release(self):
        def download(run, name, folder):
            self.assertEqual((run, name), (42, "verified-packages"))
            folder.mkdir(parents=True, exist_ok=True)
            (folder/"packages.zip").write_bytes(self.path.read_bytes())

        with patch.object(restore, "ROOT", self.root/"previous"), patch.object(restore, "download", download):
            target = self.root/"cache/packages.zip"
            restore.restore_cache(dict(id=42, head_sha="wrong"))
            self.assertFalse(target.exists())
            restore.restore_cache(dict(id=42, head_sha="main"))
            self.assertEqual(target.read_bytes(), self.path.read_bytes())

    def run_cached(self, response):
        hits = self.hits()
        (self.root/".work/reused.json").write_text(json.dumps(hits))
        (self.root/".work/hits.json").write_text(json.dumps(list(hits)))
        with patch.object(fetch, "verify", side_effect=response) as verify, patch("time.sleep"):
            fetch.main()
            for call in verify.call_args_list:
                self.assertEqual(call.args[0], self.downloads["other"])
            self.assertTrue(verify.called)
        with patch.object(scan, "ProcessPoolExecutor", ThreadPoolExecutor), \
                patch.object(scan, "scanner_version", return_value="ClamAV fixture"), \
                patch.object(scan.subprocess, "check_output", return_value="HarfBuzz fixture"), \
                patch.object(scan, "inspect") as inspect:
            scan.scan(False, use_cache=True)
            inspect.assert_not_called()
        return json.loads((self.output/"report.json").read_bytes())

    def test_hits_keep_original_scan_age_and_raw_masks(self):
        report = self.run_cached([(b"data", dict(checked=102, status=200, notice="terms"))])
        self.assertEqual(report["reused"], 2)
        self.assertEqual(report["oldest_reused"], 100)
        self.assertEqual(report["results"]["f"]["checked"], 100)
        self.assertEqual(report["results"]["g"]["checked"], 102)
        path = self.output/"specimens/f/latn-standard.png"
        with Image.open(path) as image:
            self.assertEqual(image.mode, "P")
        self.assertFalse(self.hits(100 + cache.MAX_AGE))
        self.assertEqual(set(self.hits(103)), {"p", "other"})
        with Image.open(path) as image:
            self.assertEqual(image.mode, "L")

    def test_live_failure_overrides_cached_success(self):
        for error, outages in [(ValueError("Changed notice"), []), (ValueError("HTTP 503"), ["other"])]:
            self.save()
            report = self.run_cached(error)
            self.assertEqual(set(report["results"]), {"f"})
            self.assertEqual(report["unavailable"], outages)
            self.assertEqual(set(self.hits()), {"p"})
