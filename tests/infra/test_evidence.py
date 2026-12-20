"""Recount checked-in evidence without a Docker daemon, secrets or network."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import unittest

from scripts.scan_images import db_reference, image_id

ROOT = Path(__file__).resolve().parents[2]


def report(name):
    return json.loads((ROOT / "docs" / "evidence" / name).read_bytes())


class Evidence(unittest.TestCase):
    def test_scan_inventory_reconciles_with_image_counts_and_pin(self):
        scan = report("images.json")
        self.assertEqual(scan["compose_db_reference"], db_reference((ROOT / "docker-compose.yml").read_text()))
        self.assertEqual(scan["compose_db_reference"], scan["images"]["db"]["image_id"])
        self.assertEqual(set(scan["images"]), {"api", "web", "worker", "db"})
        for name in scan["images"]:
            recipe = (ROOT / "apps" / name / "Dockerfile").read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(recipe).hexdigest(), scan["checkout_dockerfile_sha256"][name])
        images = list(scan["images"].values())
        self.assertEqual(len({image_id(x["image_id"]) for x in images}), 4)
        self.assertEqual(scan["review_required"], any(x["review"] for x in images))
        for image in images:
            matches, fixable = Counter(), Counter()
            for group in image["review"]:
                count = len(group["advisories"])
                self.assertGreater(count, 0)
                matches[group["severity"]] += count
                if group["fix"] == "fixed":
                    fixable[group["severity"]] += count
            for level in ("High", "Critical"):
                self.assertEqual(matches[level], image["matches"].get(level, 0))
                self.assertEqual(fixable[level], image["matches_with_fixes"][level])

    def test_database_and_web_base_update_did_not_reintroduce_patched_findings(self):
        images = report("images.json")["images"]
        parents = {
            "web": ["node:24.24.0-trixie-slim"],
            "db": ["pgvector/pgvector:pg16", "postgres:16-trixie"],
        }
        for name, expected in parents.items():
            dockerfile = (ROOT / "apps" / name / "Dockerfile").read_text()
            upstream = [line.split()[1] for line in dockerfile.splitlines()
                        if line.startswith("FROM ") and ":" in line]
            self.assertEqual([p.partition("@")[0] for p in upstream], expected)
            for parent in upstream:
                image_id(parent.partition("@")[2])
            self.assertTrue(images[name]["distribution"].startswith("debian 13."))
            ids = {cve for group in images[name]["review"] for cve in group["advisories"]}
            self.assertFalse(ids.intersection({
                "CVE-2026-5450", "CVE-2026-136270", "CVE-2026-84243", "CVE-2026-150246",
            }))

    def test_drill_is_synthetic_and_matches_pinned_inputs(self):
        drill, plan = report("restore.json"), report("plan.json")
        self.assertTrue(drill["synthetic"] and drill["synthetic_source_unchanged"])
        self.assertFalse(drill["release_ready"] or plan["release_authorized"] or plan["provider_calls_made"])
        self.assertTrue(drill["sentinel_fingerprints_unchanged"] and drill["resources_removed"])
        self.assertEqual(drill["image"], report("images.json")["images"]["db"]["image_id"])
        self.assertEqual(drill["pgvector"], "1.0.0")
        self.assertTrue(drill["postgres"].startswith("16."))
        self.assertEqual(drill["verified_before_and_after"]["thomas"], plan["sources"]["saying"])
        self.assertEqual(len(drill["matching_binary_copy"]), 8)
        for table in ("source_texts", "text_embeddings", "map_points"):
            self.assertEqual(drill["matching_binary_copy"][table]["rows"], plan["texts"])
        self.assertEqual(drill["matching_binary_copy"]["daily_entries"]["rows"], 2)
        for name in ("scripts/test_isolation.py", "tests/integration/test_candidate.py"):
            script = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(script).hexdigest(), drill["script_sha256"][name])
