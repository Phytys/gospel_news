"""Invented observations and thresholds for offline checks. Never use as host evidence."""
from copy import deepcopy
from pathlib import Path
import re
import tempfile
import unittest

from scripts import check_headroom as h


class HeadroomTests(unittest.TestCase):
    def setUp(self):
        names = ("echo", "spendzec", "other_1")
        self.policy = {
            "reserve": {"cpu_milli": 400, "memory_mib": 700, "disk_mib": 800, "inodes": 1000},
            "additional_peak": {"cpu_milli": 2600, "memory_mib": 1800, "disk_mib": 2400, "inodes": 3000},
            "backup_mib": 500,
            "coverage": {"min_seconds": 200, "min_samples": 10, "min_requests": 100,
                         "max_age_s": 1000, "max_disk_p95_ms": 8},
            "neighbors": {n: {"max_error_ppm": 10_000, "max_p95_ms": 90, "max_increase_ms": 5}
                          for n in names},
        }
        self.data = {
            "source": "synthetic",
            "cgroup_v2": {n: {"quota_us": cpu * 100, "period_us": 100000, "memory_bytes": mib * 1024**2,
                              "swap_bytes": 0, "pids": pids} for n, (cpu, mib, pids) in h.LIMITS.items()},
        }
        for i, phase in enumerate(h.WINDOWS):
            self.data[phase] = {
                "window": {"start": 100 + 300*i, "end": 400 + 300*i, "samples": 12,
                           "disk_p95_ms": 8, "restarts": 0, "oom_kills": 0},
                "free": {"cpu_milli": 3000, "memory_mib": 2500, "disk_mib": 3700, "inodes": 4000},
                "neighbors": {n: {"requests": 100, "errors": 1, "p95_ms": 70, "restarts": 0,
                                  "unavailable_s": 0} for n in names},
            }

    def check(self):
        return h.check(self.policy, self.data, 1000)

    def test_limit_table_matches_checked_in_compose(self):
        compose = (Path(__file__).resolve().parents[2] / "docker-compose.yml").read_text()
        services = compose.split("\nservices:\n")[1].split("\nnetworks:\n")[0]
        self.assertEqual(set(re.findall(r"^  (\w+):$", services, re.M)), set(h.LIMITS))
        for name, (milli, mib, pids) in h.LIMITS.items():
            block = services.split(f"  {name}:\n")[1].split("\n\n")[0]
            self.assertIn(f"    cpus: {milli / 1000:.2f}\n", block)
            self.assertIn(f"    mem_limit: {mib}m\n", block)
            self.assertIn(f"    memswap_limit: {mib}m\n", block)
            self.assertIn(f"    pids_limit: {pids}\n", block)

    def test_synthetic_never_passes_and_even_in_range_never_authorizes_release(self):
        self.assertEqual(self.check()["failures"], ["synthetic evidence"])
        self.data["source"] = "existing_monitoring"  # Exercise the branch with invented data.
        result = self.check()
        self.assertEqual(result["status"], "within_supplied_limits")
        self.assertFalse(result["release_authorized"])
        self.assertEqual(set(result["margin_above_reserve"]["baseline"].values()), {0})

    def test_peak_includes_backup_and_recovery_reserve(self):
        self.policy["backup_mib"] += 1
        self.data["during"]["free"]["inodes"] = 999
        self.data["recovery"]["free"]["memory_mib"] = 699
        self.assertEqual(self.check()["failures"][1:], [
            "baseline insufficient disk_mib", "during insufficient inodes", "recovery insufficient memory_mib"])
        self.policy["additional_peak"]["cpu_milli"] = 1999
        with self.assertRaises(ValueError):
            self.check()

    def test_cgroup_limits_are_required_for_every_service(self):
        for service in h.LIMITS:
            for field in self.data["cgroup_v2"][service]:
                with self.subTest(service=service, field=field):
                    groups = deepcopy(self.data["cgroup_v2"])
                    groups[service][field] += 1
                    result = h.check(self.policy, dict(self.data, cgroup_v2=groups), 1000)
                    self.assertIn(f"{service} effective cgroup limits", result["failures"])
        self.data["cgroup_v2"]["worker"] = {"configured": True}
        with self.assertRaises(ValueError):
            self.check()

    def test_neighbors_degraded_or_absent(self):
        self.data["during"]["neighbors"]["echo"]["p95_ms"] = 76
        self.data["recovery"]["neighbors"]["spendzec"]["errors"] = 2
        self.data["during"]["neighbors"]["other_1"]["unavailable_s"] = 1
        self.assertEqual(self.check()["failures"][1:], [
            "during echo service level", "during other_1 service level", "recovery spendzec service level"])
        del self.data["during"]["neighbors"]["other_1"]
        with self.assertRaises(ValueError):
            self.check()
        del self.policy["neighbors"]["echo"]
        with self.assertRaisesRegex(ValueError, "roster"):
            self.check()

    def test_insufficient_or_inconsistent_coverage(self):
        self.data["baseline"]["window"]["samples"] = 9
        self.data["during"]["neighbors"]["echo"]["requests"] = 99
        self.data["recovery"]["window"]["oom_kills"] = 1
        self.assertEqual(len(self.check()["failures"]), 4)
        for start in (399, 401):
            self.data["during"]["window"]["start"] = start
            with self.assertRaises(ValueError):
                self.check()
        self.data["during"]["window"]["start"] = 400
        with self.assertRaises(ValueError):
            h.check(self.policy, self.data, 1200)

    def test_bad_values_and_duplicate_keys_are_rejected(self):
        for bad in (None, float("nan"), float("inf"), False, -1, "max", 1.25):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                self.data["during"]["free"]["memory_mib"] = bad
                self.check()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "export.json"
            path.write_text('{"baseline":{"disk":0,"disk":2000}}')
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                h.read_json(path)
