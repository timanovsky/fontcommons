import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from checks.build import assemble, safe_cell, markdown_text
from checks.catalog import check_url, digest, inspection_key, load, strict
from checks.fetch import fetch, verify, notice_text_hash
from checks.scan import unpack, antivirus, inspect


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
        self.assertEqual(families["f-7ad062ej"]["download"], families["f-nz6b5qk3"]["download"])
        self.assertEqual(len(licenses["OFL-1.1"]["uses"]),10)
        self.assertIn("members",downloads["p-8e9apfbh"])

    def test_guide_metadata(self):
        text = markdown_text("My [link](https://example.org)\n# Heading <tag>")
        self.assertNotIn("\n",text)
        self.assertNotIn("](",text)
        self.assertNotIn("<tag>",text)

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
        run.return_value.stdout = b"302 text/html\nhttps://unapproved.example/file"
        with self.assertRaises(ValueError):
            fetch("https://allowed.example/x",1024,"cdn.example")
        self.assertEqual(run.call_count,1)

    @patch("checks.fetch.fetch")
    def test_publisher_response(self, get):
        _, downloads, _ = load()
        item = dict(downloads["p-kv06dpgv"])
        body = b"sample"
        item.update(sha256=digest(body), bytes=len(body))
        check_url(item["url"], item["url"])
        hit = (body, "www.cdac.in", "application/zip")
        notice = (b"<main>"+item["notice_phrase"].encode()+b"</main>", "www.cdac.in", "text/html")
        get.side_effect = [hit, notice]
        policy = {"notice_text_sha256":notice_text_hash(notice[0])}
        self.assertEqual(verify(item, policy)[0], body)
        self.assertEqual(notice_text_hash(b"token"+notice[0]),policy["notice_text_sha256"])
        get.side_effect = [hit, (notice[0].replace(b"</main>", b" new terms</main>"), *notice[1:])]
        with self.assertRaisesRegex(ValueError, "Publisher text changed"):
            verify(item, policy)
        for responses in ([(body, "example.org", "text/html")],
                          [(b"change", "example.org", "application/zip")],
                          [hit, (b"changed", "example.org", "text/html")]):
            get.side_effect = responses
            with self.assertRaises(ValueError):
                verify(item, policy)
        item.pop("notice_phrase")
        item["notice_sha256"] = "0"*64
        get.side_effect = [hit, notice]
        with self.assertRaises(ValueError):
            verify(item, policy)

    def test_deferred_and_invalid_fonts(self):
        for data in [b"ttcf", b"woff", b"nonsense"]:
            item = {"sha256":digest(data), "bytes":len(data), "format":"ttf"}
            with self.assertRaises(ValueError):
                inspect(data, item, preview=True)

    def test_archive(self):
        for name in ["../x.ttf","/x.ttf","folder/../x.ttf","x\\y.otf","x.zip","app.exe"]:
            with self.assertRaises(ValueError):
                unpack(*zipcase(name))
        raw, meta = zipcase("oversize.ttf", b"abc")
        with patch("checks.scan.MB", 0), self.assertRaises(ValueError):
            unpack(raw, meta)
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
        families, downloads, licenses = load()
        record = {"font_hash":downloads["p-ybp1269d"]["sha256"],"checked":10}
        report = dict(preview=False,at=10,records=inspection_key(families, downloads, licenses),
                      results={"f-mv68490v":record},engine="ClamAV test")
        self.assertEqual(assemble(report,False,11)[0]["id"],"f-mv68490v")
        with patch("checks.build.read",return_value=["p-ybp1269d"]):
            self.assertEqual(assemble(report,False,11),[])
        with self.assertRaises(ValueError):
            assemble(report,False,200000)
        with self.assertRaises(ValueError):
            assemble(report,True,11)
        archive = downloads["p-8e9apfbh"]["members"]
        report["results"] = {k: dict(checked=10, font_hash=archive[families[k]["member"]])
                             for k in ["f-7ad062ej", "f-nz6b5qk3"]}
        self.assertEqual(len(assemble(report, False, 11)), 2)
        member = report["results"]["f-7ad062ej"]["font_hash"]
        with patch("checks.build.read", return_value=[member]):
            self.assertEqual(assemble(report, False, 11), [])
        report["records"] = "outdated"
        with self.assertRaises(ValueError):
            assemble(report,False,11)
