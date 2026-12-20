"""Offline reporting tests. No Docker or external tools required."""

import contextlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import scan_images as scan  # noqa: E402

ID = "sha256:" + "a" * 64


def match(advisory, severity, fixes=()):
    return {
        "artifact": {"type": "deb", "name": "example", "version": "1"},
        "vulnerability": {
            "id": advisory, "severity": severity,
            "fix": {"state": "fixed" if fixes else "not-fixed", "versions": list(fixes)},
        },
    }


def fixture():
    return {
        "source": {"target": {"imageID": ID, "os": "linux", "architecture": "amd64"}},
        "distro": {"name": "debian", "version": "13"},
        "descriptor": {
            "name": "grype", "version": "example", "timestamp": "now",
            "db": {"status": {"valid": True, "schemaVersion": "v6", "built": "now", "from": "source"}},
            "configuration": {
                "externalSources": {"enable": False}, "search": {"scope": "squashed"},
                "only-fixed": False, "only-notfixed": False, "ignore-wontfix": "", "exclude": [],
            },
        },
        "matches": [
            match("example-b", "High", ["2"]), match("example-a", "High", ["2"]),
            match("example-c", "Critical"), match("example-d", "Low"),
        ],
    }


class ImageScanTest(unittest.TestCase):
    def test_exact_images_only(self):
        for value in ("web:latest", "sha256:abc", "-o", "sha256:" + "A" * 64):
            with self.assertRaises(ValueError):
                scan.image_id(value)
        with self.assertRaises(ValueError):
            scan.summarize(fixture(), "sha256:" + "b" * 64)
        with self.assertRaises(ValueError):
            scan.scan_images({service: ID for service in scan.APP_SERVICES})
        compose = (ROOT / "docker-compose.yml").read_text()
        pin = scan.db_reference(compose)
        self.assertEqual(scan.image_id(pin), pin)
        for bad in (compose + "\n" + compose, compose.replace(pin, "sha256:latest"),
                    compose.replace(pin, "pgvector/pgvector:pg16"), compose.replace("  db:", "  other:")):
            with self.assertRaises(ValueError):
                scan.db_reference(bad)

    def test_scanner_rejects_bad_db_external_access_and_filters(self):
        report = fixture()
        self.assertEqual(scan.scanner_info(report)["version"], "example")
        descriptor = report["descriptor"]
        descriptor["db"]["status"]["from"] = "https://mirror.invalid/report?token=private"
        self.assertNotIn("private", json.dumps(scan.scanner_info(report)))
        descriptor["db"]["status"]["valid"] = False
        with self.assertRaises(ValueError):
            scan.scanner_info(report)
        descriptor["db"]["status"]["valid"] = True
        config = descriptor["configuration"]
        for key, value in (("only-fixed", True), ("exclude", ["/lib"]), ("externalSources", {"enable": True})):
            with patch.dict(config, {key: value}), self.assertRaises(ValueError):
                scan.scanner_info(report)

    def test_summary_is_scoped_and_includes_unfixed_advisories(self):
        sample = fixture()
        sample["source"]["target"]["config"] = "PRIVATE_METADATA"
        summary = scan.summarize(sample, ID)
        self.assertNotIn("PRIVATE_METADATA", json.dumps(summary))
        self.assertEqual(summary["matches"], {"Critical": 1, "High": 2, "Low": 1})
        self.assertEqual(summary["matches_with_fixes"], {"Critical": 0, "High": 2})
        critical, high = summary["review"]
        self.assertEqual(critical["fix"], "not-fixed")
        self.assertEqual(high["fixed_in"], ["2"])
        self.assertEqual(high["advisories"], ["example-a", "example-b"])

    def test_report_and_exit_codes(self):
        args = ["scan_images", "--web", "web", "--api", "api", "--worker", "worker"]
        with patch.object(sys, "argv", args), patch.object(scan, "scan_images") as run:
            for review, status in ((True, 2), (False, 0)):
                run.return_value = {"review_required": review}
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    self.assertEqual(scan.main(), status)
                self.assertEqual(json.loads(stdout.getvalue()), run.return_value)
            run.side_effect = ValueError()
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(scan.main(), 1)
            self.assertEqual(stdout.getvalue(), "")
