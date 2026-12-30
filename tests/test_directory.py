import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from checks.build import assemble, safe_cell
from checks.catalog import check_url, digest, load, strict
from checks.fetch import fetch
from checks.scan import unpack, antivirus


def zipcase(name, data=b"test"):
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as z:
        z.writestr(name, data)
    raw = buffer.getvalue()
    return raw, {"sha256": digest(raw), "format":"zip", "bytes":len(raw), "members":{name:digest(data)}}


class CatalogTests(unittest.TestCase):
    def test_data(self):
        families, downloads, licenses = load()
        self.assertGreaterEqual(len(families),30)
        self.assertGreaterEqual(len({f["publisher"] for f in families.values()}),5)
        self.assertEqual(families["ipaexg"]["download"], families["ipaexm"]["download"])
        self.assertEqual(len(licenses["OFL-1.1"]["uses"]),10)
        self.assertIn("members",downloads["ipaex"])

    def test_rules(self):
        prefix = "https://downloads.example/fonts/"
        check_url(prefix+"hi%5Bwght%5D.ttf", prefix)
        for url in [prefix+"../foo",prefix+"x%2fy",prefix+"?foo=bar",
                    "file:///etc/hosts", "https://downloads.example@other.invalid/fonts/file"]:
            with self.assertRaises(ValueError):
                check_url(url, prefix)
        with self.assertRaises(ValueError):
            strict([("key",1),("key",2)])
        self.assertEqual(safe_cell("=0"),"'=0")

    @patch("checks.fetch.socket.getaddrinfo",return_value=[(0,0,0,0,("127.0.0.1",443))])
    def test_private_address(self, resolve):
        with self.assertRaises(ValueError):
            fetch("https://allowed.example/x",1024)

    @patch("checks.fetch.socket.getaddrinfo",return_value=[(0,0,0,0,("8.8.8.8",443))])
    @patch("checks.fetch.subprocess.run")
    def test_redirect(self, run, resolve):
        run.return_value.returncode = 0
        run.return_value.stdout = b"302 https://unapproved.example/file"
        with self.assertRaises(ValueError):
            fetch("https://allowed.example/x",1024,"cdn.example")
        self.assertEqual(run.call_count,1)

    def test_archive(self):
        for name in ["../x.ttf","/x.ttf","folder/../x.ttf","x\\y.otf","x.zip","app.exe"]:
            with self.assertRaises(ValueError):
                unpack(*zipcase(name))
        raw, meta = zipcase("font/A.ttf")
        self.assertEqual(unpack(raw,meta),{"font/A.ttf":b"test"})
        meta["members"]["font/A.ttf"]="0"*64
        with self.assertRaises(ValueError):
            unpack(raw, meta)
        with self.assertRaises(ValueError):
            unpack(raw+b"new",meta)

    @patch("checks.scan.subprocess.run")
    def test_scan_fails_closed(self, run):
        for code, message in [(0,""),(0,"skipped"),(1,"virus FOUND"),(2,"error")]:
            run.return_value.returncode = code
            run.return_value.stdout = message
            run.return_value.stderr = ""
            with self.assertRaises(ValueError):
                antivirus([Path("sample.ttf")])

    def test_publication(self):
        families, downloads, _ = load()
        record = {"font_hash":downloads["amiri"]["sha256"],"checked":10}
        report = dict(preview=False,at=10,records=digest(json.dumps([families,downloads],sort_keys=True).encode()),
                      results={"amiri":record},engine="ClamAV test")
        self.assertEqual(assemble(report,False,11)[0]["id"],"amiri")
        with patch("checks.build.read",return_value=["amiri"]):
            self.assertEqual(assemble(report,False,11),[])
        with self.assertRaises(ValueError):
            assemble(report,False,200000)
        with self.assertRaises(ValueError):
            assemble(report,True,11)
        report["records"] = "outdated"
        with self.assertRaises(ValueError):
            assemble(report,False,11)
