"""Small deterministic tests for both retrieval paths. No model or provider."""
import json
import unittest
from unittest.mock import patch

from app.settings import Settings
from scripts import eval_retrieval as bench


def source(kind, n, active=True):
    return dict(chunk_type=kind, tradition="thomas" if kind == "saying" else "canonical",
                ref_label=f"{kind} {n}", is_active=active)


class Retrieval(unittest.TestCase):
    def setUp(self):
        self.rows = [source("saying", i) for i in range(1, 10)] + [source("passage", i) for i in range(1, 14)]
        self.rows.extend([source("verse", 1), source("saying", 0, False)])
        self.vectors = [[float(r["ref_label"].split()[1]) + 1] for r in self.rows]
        self.cases = [dict(id="test", group="direct", en="first", sv="last",
                           saying=["saying 9"], passage=["passage 13", "passage 12"])]
        self.queries = [[1], [14]]

    def test_pinned_input_and_interleaving(self):
        cases = bench.load_cases()
        texts = bench.query_texts(cases)
        self.assertEqual(len(texts), 30)
        self.assertEqual(texts[::2], [c["en"] for c in cases])
        self.assertEqual(texts[1::2], [c["sv"] for c in cases])
        with patch.object(bench, "CASES_SHA256", "0" * 64), self.assertRaises(ValueError):
            bench.load_cases()

    def test_default_reflect_limits_match_settings(self):
        self.assertEqual(bench.TOP_K["saying"], Settings.model_fields["ask_thomas_candidates"].default)
        self.assertEqual(bench.TOP_K["passage"], Settings.model_fields["ask_canonical_candidates"].default)

    def test_separate_pools_exact_cutoffs_and_best_target(self):
        ranked = bench.rank_candidates(self.rows, self.vectors, self.queries)
        self.assertEqual(ranked[0]["saying"], list(range(9)))
        self.assertEqual(ranked[1]["passage"], list(reversed(range(9, 22))))
        report = bench.evaluate(self.rows, self.vectors, self.cases, self.queries)
        json.dumps(report, allow_nan=False)
        self.assertEqual(report["summary"], [
            dict(group="direct", kind="saying", k=8, total=1, en=0, sv=1),
            dict(group="direct", kind="passage", k=12, total=1, en=1, sv=1),
        ])
        self.assertEqual(report["results"][0]["en"]["rank"], 9)
        self.assertEqual(report["results"][1]["en"]["rank"], 12)
        self.assertEqual(report["results"][1]["sv"]["rank"], 1)

    def test_invalid_queries_and_missing_target_fail(self):
        for queries in [[[1]], [[0], [1]], [[1, 2], [1, 2]], [[1], [float("nan")]], [["1"], ["2"]]]:
            with self.subTest(queries=queries), self.assertRaises(ValueError):
                bench.evaluate(self.rows, self.vectors, self.cases, queries)
        self.cases[0]["passage"].append("missing")
        with self.assertRaises(ValueError):
            bench.evaluate(self.rows, self.vectors, self.cases, self.queries)

    def test_published_e5_hits_recompute_from_reported_candidates(self):
        # Checks evidence consistency offline. Re-encoding requires the pinned model and snapshots.
        data = json.loads((bench.CASES.parents[2] / "docs/evidence/e5.json").read_bytes())
        self.assertEqual(data["sha256"]["retrieval_cases.json"], bench.CASES_SHA256)
        self.assertEqual((data["model"], data["revision"]), (bench.E5_MODEL, bench.E5_COMMIT))
        self.assertEqual((data["sources"], data["queries"], data["dimensions"]), (4684, 30, 384))
        expected = {(c["id"], kind): c[kind] for c in bench.load_cases() for kind in bench.TOP_K if c[kind]}
        for case in data["results"]:
            self.assertEqual(case["targets"], expected.pop((case["id"], case["kind"])))
            for lang in bench.LANGUAGES:
                labels = case[lang]["top"]
                self.assertEqual(len(labels), bench.TOP_K[case["kind"]])
                first = next((i+1 for i, label in enumerate(labels) if label in case["targets"]), None)
                rank = case[lang]["rank"]
                self.assertEqual(first, rank if rank <= len(labels) else None)
        self.assertFalse(expected)
        for group in data["summary"]:
            cases = [c for c in data["results"] if (c["group"], c["kind"]) == (group["group"], group["kind"])]
            self.assertEqual(len(cases), group["total"])
            for lang in bench.LANGUAGES:
                hits = sum(bool(set(c["targets"]) & set(c[lang]["top"])) for c in cases)
                self.assertEqual(hits, group[lang])
