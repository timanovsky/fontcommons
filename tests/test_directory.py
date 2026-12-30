import io
from pathlib import Path
import subprocess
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

    def test_encoded_spaces_only_for_exact_files(self):
        root = "https://example.com/fonts/"
        approved = root + "Icons%20Regular.otf"
        check_url(approved, root, exact_files=[approved])
        for url in (approved, root+"Other%20Regular.otf"):
            with self.assertRaises(ValueError):
                check_url(url, root)
        with self.assertRaises(ValueError):
            check_url(root+"Other%20Regular.otf", root, exact_files=[approved])

    def test_woff_limits(self):
        for blob in (b"wOFF", b"wOFF"+bytes(40),
                     b"wOFF"+bytes(4)+(44).to_bytes(4, "big")+bytes(4)+b"\xff"*4+bytes(24)):
            entry = dict(format="woff", sha256=digest(blob), bytes=len(blob))
            with self.assertRaises(ValueError):
                unpack(blob, entry)

    @patch("checks.scan.additional_members")
    def test_archive_rules_shared(self, stream):
        raw = b"package"
        for fmt in ("7z", "tar.gz"):
            member = "dir/Regular.ttf"
            blob = b"font"
            record = dict(sha256=digest(raw), format=fmt, bytes=len(raw),
                          members={member:digest(blob)})
            stream.return_value = [(member, False, blob)]
            self.assertEqual(unpack(raw, record), {member:blob})
            for bad in ("../a.ttf", "a.exe", "dir/other.ttf", member.upper(), member):
                stream.return_value = [(member, False, blob), (bad, False, blob)]
                with self.assertRaises(ValueError):
                    unpack(raw, record)
            stream.return_value = []
            with self.assertRaises(ValueError):
                unpack(raw, record)

    def test_targz_reader(self):
        import importlib.util
        import tarfile
        if not importlib.util.find_spec("libarchive"):
            self.skipTest("libarchive is installed in the verification container")
        for link in (False, True):
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as package:
                item = tarfile.TarInfo("Regular.ttf")
                if link:
                    item.type = tarfile.SYMTYPE
                    item.linkname = "outside"
                else:
                    item.size = 4
                package.addfile(item, io.BytesIO(b"font"))
            raw = buf.getvalue()
            entry = dict(sha256=digest(raw), format="tar.gz", bytes=len(raw),
                         members={"Regular.ttf":digest(b"font")})
            if link:
                with self.assertRaises(ValueError):
                    unpack(raw, entry)
            else:
                self.assertEqual(unpack(raw, entry), {"Regular.ttf":b"font"})

    @patch("checks.scan.subprocess.run")
    @patch("checks.scan.antivirus")
    def test_scan_all_but_retain_only_requested_faces(self, antivirus, ots):
        ots.return_value.returncode = 0
        ots.return_value.stderr = b""
        parts = {"regular.ttf": b"\0\1\0\0regular", "bold.ttf": b"\0\1\0\0bold",
                 "LICENSE": b"terms"}
        buf = io.BytesIO()
        with ZipFile(buf, "w") as archive:
            for name, part in parts.items():
                archive.writestr(name, part)
        data = buf.getvalue()
        entry = dict(sha256=digest(data), bytes=len(data), format="zip",
                     members={k:digest(v) for k,v in parts.items()})
        self.assertEqual(inspect(data, entry, False, {"regular.ttf"}), {"regular.ttf":parts["regular.ttf"]})
        self.assertEqual(ots.call_count, 2)
        self.assertEqual(antivirus.call_count, 4)
        entry["members"]["bold.ttf"] = "0"*64
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            inspect(data, entry, False, {"regular.ttf"})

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

    @patch("checks.scan.subprocess.run")
    def test_scan_timeout_is_bounded_and_fails_closed(self, run):
        run.side_effect = subprocess.TimeoutExpired("clamdscan", 270)
        with self.assertRaises(subprocess.TimeoutExpired):
            antivirus([Path("original")])
        config = (Path(__file__).resolve().parents[1]/"checks/clamd.conf").read_text()
        limit = int(next(line.split()[1] for line in config.splitlines() if line.startswith("MaxScanTime ")))
        self.assertGreater(limit, 0)
        self.assertLess(limit, run.call_args.kwargs["timeout"]*1000)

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
