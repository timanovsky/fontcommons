from datetime import datetime, timezone
import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from checks import build, restore
from checks.availability import WARNING, cutoff, evidence, outage_status, retained
from checks.fetch import network_failure
from checks.writing import registry


def utc(year, month, day):
    return int(datetime(year, month, day, 11, 8, 3, tzinfo=timezone.utc).timestamp())


class AvailabilityTests(unittest.TestCase):
    def test_calendar_boundaries(self):
        last = utc(2023, 11, 30)
        self.assertEqual(cutoff(last), utc(2024, 2, 29))
        self.assertEqual(cutoff(utc(2024, 11, 30)), utc(2025, 2, 28))
        self.assertEqual(cutoff(utc(2026, 1, 31)), utc(2026, 4, 30))
        self.assertEqual(outage_status(last, last + WARNING), "unconfirmed")
        self.assertEqual(outage_status(last, last + WARNING + 1), "warning")
        self.assertEqual(outage_status(last, cutoff(last)-1), "warning")
        self.assertEqual(outage_status(last, cutoff(last)), "expired")
        with self.assertRaises(ValueError):
            outage_status(last, last - 1)

    def test_transport_only(self):
        for exc in (socket.gaierror(), OSError("curl status 28"), ValueError("HTTP 404"),
                    ValueError("HTTP 503")):
            self.assertTrue(network_failure(exc))
        for exc in (ValueError("Changed notice"), ValueError("Changed file"),
                    ValueError("Unapproved redirect"), OSError("curl status 60"),
                    ValueError("Blocked"), ValueError("OpenType validation failed")):
            self.assertFalse(network_failure(exc))

    def test_placeholder_keeps_cached_specimen_without_old_language_claims(self):
        rules = registry()
        key = "f-ywjfchjs"
        row = json.loads((build.ROOT/f"catalog/revisions/{key}@1.json").read_bytes())
        family, file = row["family"], row["file"]
        file["url"] = "official"
        last = utc(2024, 1, 31)
        row["info"].update(checked=last, notice=file["notice_sha256"], status=200,
                           media="font/ttf", host="example.org")
        package = family["download"]
        catalog = ({key:family}, {package:file}, {family["license"]:row["terms"]})
        report = dict(commit="main", at=last+1, unavailable=[package])
        with TemporaryDirectory() as tmp, patch.object(build, "ROOT", Path(tmp)), \
                patch.object(build, "load", return_value=catalog):
            root = Path(tmp)
            for name in ("blocked", "featured"):
                build.export(root/f"catalog/{name}.json", [])
            prior = root/".work/previous"
            build.export(prior/"last-verified.json", dict(families={key:evidence(row)}))
            site = prior/"site"
            (site/"assets").mkdir(parents=True)
            (site/f"assets/{key}.png").touch()
            samples = {m:dict(text=rules["scripts"]["Cyrl"][m], image=f"cyrl-{m}.png")
                       for m in ("standard", "letters", "numerals")}
            old_info = dict(row["info"], writing={"Cyrl":dict(samples=samples)},
                            orthographies={"ru":dict(sample=samples["standard"], review=None)})
            build.export(site/f"v1/{key}.json", dict(preview=False, record=dict(row, info=old_info),
                                                    registry_version=2))
            rows = []
            self.assertEqual(build.retain_outages(rows, report, {key:[row]}, rules), {key:site})
            for field in ("scripts", "languages", "writing", "orthographies"):
                self.assertFalse(rows[0]["info"][field])

    def test_outage_across_registry_upgrade(self):
        key = "f-0ch0zqt6"
        row = json.loads((build.ROOT/f"catalog/revisions/{key}@2.json").read_bytes())
        family, file = row["family"], row["file"]
        file["url"] = "official"
        last = utc(2026, 1, 31)
        rules = registry()
        previous = dict(version=2, languages={k: rules["languages"][k] for k in ("hi", "en")})
        previous["languages"]["en"] = dict(previous["languages"]["en"], repertoire="different")
        samples = {k:dict(sample=dict(image=f"lang-{k}.png", text=v["text"]), review=None)
                   for k, v in previous["languages"].items()}
        row["info"].update(checked=last, notice="notice", status=200, media="application/zip",
                           host="example.org", writing={}, orthographies=samples)
        package = family["download"]
        catalog = ({key:family}, {package:file}, {family["license"]:row["terms"]})
        run = dict(id=123, head_sha="a"*64)
        report = dict(commit="next", at=last+1, unavailable=[package])
        with TemporaryDirectory() as tmp, patch.object(build, "ROOT", Path(tmp)), \
                patch.object(build, "load", return_value=catalog):
            root = Path(tmp)
            for name in ("blocked", "featured"):
                build.export(root/f"catalog/{name}.json", [])
            prior = root/".work/previous"
            build.export(prior/"last-verified.json", dict(families={key:evidence(row)}))
            site = prior/"site"
            (site/"assets").mkdir(parents=True)
            (site/f"assets/{key}.png").touch()
            meta = dict(preview=False, registry_version=2, commit=run["head_sha"])
            build.export(site/"v1/index.json", meta)
            build.export(site/f"v1/{key}.json", dict(meta, record=row))

            def retained_info():
                rows = []
                build.retain_outages(rows, report, {key:[row]}, rules)
                return rows[0]["info"]

            self.assertFalse(retained_info()["languages"])
            with patch.object(restore, "ROOT", prior), patch.object(restore, "download"), \
                    patch.object(restore.subprocess, "check_output", return_value=json.dumps(previous).encode()) as git:
                with self.assertRaisesRegex(ValueError, "Unexpected specimen snapshot"):
                    restore.restore_site(dict(run, head_sha="b"*64))
                restore.restore_site(run)
                git.assert_called_once_with(["git", "show", run["head_sha"]+":catalog/writing.json"],
                                            stderr=restore.subprocess.PIPE)
            info = retained_info()
            self.assertEqual(info["checked"], last)
            self.assertEqual(set(info["orthographies"]), {"hi"})
            self.assertEqual(info["languages"], {rules["languages"]["hi"]["name"]: samples["hi"]["sample"]["text"]})

    def test_rolling_state_and_recovery(self):
        key = "f-0ch0zqt6"
        last = utc(2024, 1, 31)
        family = dict(name="Test", category="Display", download="p", face_id="a", license="OFL", member="font.ttf")
        file = dict(sha256="package", url="official", notice="license", notice_sha256="terms",
                    members={"font.ttf":"face"})
        info = dict(checked=last, notice="terms", font_hash="face", status=200,
                    media="application/zip", host="example.org")
        good = dict(id=key, family=family, file=file, info=info, availability="verified", rank=0)
        history = {key:[dict(info={"font_hash":"face"})]}
        catalog = ({key:family}, {"p":file}, {"OFL":{}})
        report = dict(commit="main", at=last, unavailable=["p"])
        old = evidence(good)
        for change in (dict(url="other"), dict(sha256="other"), dict(notice="other"),
                       dict(members={"font.ttf":"changed"})):
            self.assertIsNone(retained(family, file | change, old, last))

        with TemporaryDirectory() as tmp, patch.object(build, "ROOT", Path(tmp)), \
                patch.object(build, "load", return_value=catalog), patch.object(build, "read", return_value=[]):
            root = Path(tmp)/".work"
            prior = root/"previous"/"last-verified.json"
            prior.parent.mkdir(parents=True)

            def run(at, rows, offline=True):
                build.retain_outages(rows, dict(report, at=at, unavailable=["p"] if offline else []),
                                     history, {"placeholder_faces": {}})
                state = (root/"next"/"last-verified.json").read_bytes()
                prior.write_bytes(state)
                return json.loads(state)["families"]

            self.assertEqual(run(last, []), {})
            self.assertEqual(run(last, [good], False)[key], old)
            for at, status in [(last+1, "unconfirmed"), (last+WARNING+1, "warning")]:
                rows = []
                self.assertEqual(run(at, rows)[key], old)
                self.assertEqual(rows[0]["availability"], status)
                self.assertEqual(rows[0]["info"]["checked"], last)
                self.assertEqual(rows[0]["file"]["url"], "official")
            rows = []
            self.assertEqual(run(cutoff(last), rows)[key], old)
            self.assertFalse(rows)
            new = dict(good, info=dict(info, checked=cutoff(last)+1))
            self.assertEqual(run(cutoff(last)+1, [new], False)[key], evidence(new))
            self.assertEqual(run(cutoff(last)+2, [], False), {})
            self.assertEqual(run(cutoff(last)+3, []), {})
            run(cutoff(last)+4, [new], False)
            with patch.object(build, "read", return_value=["face"]):
                self.assertEqual(run(cutoff(last)+5, []), {})
