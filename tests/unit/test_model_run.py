"""Network-free billing, provenance, fail-closed and complete evaluation tests."""
from argparse import Namespace
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

import httpx
import numpy as np

from scripts import verify_models as v
from scripts.eval_provider import Run, paid_run, verify_cap
from test_review_reflections import answer

Client = httpx.Client  # Capture the unpatched constructor before injecting a mock transport.


CAP = {"limit": 5, "limit_remaining": 5, "limit_reset": None, "include_byok_in_limit": True}


class SpendingGuards(unittest.TestCase):
    def test_explicit_capped_nonrenewing_key(self):
        verify_cap(CAP, 480, 500)
        for key, value in [("limit", 6), ("limit", -1), ("limit", True), ("limit", None),
                           ("limit_remaining", 4), ("limit_remaining", 5.01),
                           ("limit_remaining", float("inf")), ("limit_remaining", float("nan")),
                           ("limit_reset", "monthly"), ("include_byok_in_limit", False)]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                verify_cap({**CAP, key: value}, 480, 500)

    @patch("scripts.eval_provider.httpx.Client")
    def test_no_paid_transport_without_every_guard(self, client):
        for approved, cap, key, runtime in [(False, 500, "x"*30, ""), (True, None, "x"*30, ""),
                                            (True, 479, "x"*30, ""), (True, 500, "", ""),
                                            (True, 500, "x"*30, "runtime")]:
            with patch.dict(os.environ, GOSPEL_EVAL_KEY=key, OPENROUTER_API_KEY=runtime), \
                    self.assertRaises(ValueError), paid_run(None, 8, 60, authorized=approved, max_cents=cap):
                self.fail("Not authorized")
        client.assert_not_called()

    def test_usage_mismatch_and_transport_failure_consume_call_without_logging_body(self):
        metered = dict(cost=0.01, prompt_tokens=1, total_tokens=1)
        for bad in [{"model": "other", "usage": metered}, {"usage": {}}, {"usage": {"cost": .03}},
                    {"error": "secret echo"}, {"usage": {"cost": True}}]:
            with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json=bad))) as client:
                log = io.StringIO()
                run = Run(client, log, 1, 2)
                for _ in range(2):
                    with self.assertRaises((ValueError, KeyError)):
                        run.send({"model": v.MODEL, "input": ["private prompt"]}, lambda data: data)
                self.assertEqual(len(log.getvalue().splitlines()), 1)
                self.assertEqual(json.loads(log.getvalue())["status"], "incomplete")
                self.assertNotIn("secret", log.getvalue())
                self.assertNotIn("private", log.getvalue())

    def test_malformed_schema_is_charged_logged_and_stops_before_a_retry(self):
        bad = {"model": v.REFLECT, "usage": {"cost": .04, "prompt_tokens": 1, "completion_tokens": 1,
                                             "total_tokens": 2},
               "choices": [{"finish_reason": "stop", "message": {"content": "malformed private answer"}}]}
        with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json=bad))) as client:
            log = io.StringIO()
            run = Run(client, log, 1, 60)
            with self.assertRaises(ValueError):
                run.send({"model": v.REFLECT}, lambda data: v.parse_notes(data, v.AskLLMOutput))
            self.assertEqual(run.remaining, 0)
            self.assertEqual(json.loads(log.getvalue())["status"], "invalid_response")
            self.assertEqual(json.loads(log.getvalue())["cost_usd"], "0.04")
            self.assertNotIn("private", log.getvalue())

    def test_batch_boundaries_measure_utf8_bytes_and_item_count(self):
        texts = ["å"*8000, "X"] + ["y"]*128
        self.assertEqual([len(x["input"]) for x in v.batches(texts)], [1, 128, 1])
        with self.assertRaises(ValueError):
            list(v.batches(["å"*8001]))


class ModelWorkflow(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, GOSPEL_EVAL_KEY="synthetic-key-for-this-test"))
        rows = [dict(id=UUID(int=i+1), text=f"Fixture {i}", ref_label=f"Ref {i}", is_active=True,
                     tradition="canonical" if i < 16 else "thomas",
                     chunk_type="passage" if i < 16 else "saying") for i in range(28)]
        self.enterContext(patch.object(v, "source_records", return_value=rows))
        self.enterContext(patch.object(v, "load_cases", return_value=[
            dict(id="sample", en="test", sv="test", group="life", saying=[], passage=["Ref 0"])
        ]))
        self.received = []
        self.cap = CAP
        self.client = self.enterContext(patch("scripts.eval_provider.httpx.Client", wraps=self.make_client))
        self.args = Namespace(stage="plan", snapshots=self.base, bundle=None, manifest_sha256=None,
                              output=None, authorize_paid_evaluation=False, max_cents=500)

    def make_client(self, **kwargs):
        self.assertFalse(kwargs["trust_env"])
        self.assertFalse(kwargs["follow_redirects"])
        return Client(transport=httpx.MockTransport(self.respond), **kwargs)

    def respond(self, request):
        self.assertEqual(request.url.host, "openrouter.ai")
        if request.method == "GET":
            self.assertEqual(request.url.path, "/api/v1/key")
            return httpx.Response(200, json={"data": self.cap})
        body = json.loads(request.content)
        self.received.append(body)
        self.assertFalse(body["provider"]["allow_fallbacks"])
        result = dict(usage=dict(cost=0.001, prompt_tokens=12, total_tokens=12), model=body["model"])
        if "input" in body:
            self.assertEqual(request.url.path, "/api/v1/embeddings")
            self.assertEqual(body["dimensions"], 1536)
            result["data"] = [dict(index=i, embedding=[i+1]+[0]*1535)
                              for i in reversed(range(len(body["input"])))]
        else:
            self.assertEqual(request.url.path, "/api/v1/chat/completions")
            self.assertTrue(body["response_format"]["json_schema"]["strict"])
            notes = answer(json.loads(body["messages"][1]["content"]))
            result["choices"] = [dict(finish_reason="stop", message=dict(content=notes.model_dump_json()))]
            result["usage"].update(total_tokens=24, completion_tokens=12)
        return httpx.Response(200, json=result)

    def stage(self, stage):
        self.args.stage = stage
        self.args.output = self.base / stage
        return v.execute(self.args)

    def export(self):
        self.args.authorize_paid_evaluation = True
        result = self.stage("embed")
        self.args.bundle = self.base / "embed"
        self.args.manifest_sha256 = result["manifest_sha256"]
        self.assertEqual(result["cost_usd"], "0.002")
        self.assertFalse(result["release_authorized"])

    def test_default_and_rejected_preflight_make_no_posts(self):
        self.assertEqual(self.stage("plan")["provider_calls_made"], 0)
        with self.assertRaises(ValueError):
            self.stage("embed")
        self.assertFalse(self.args.output.exists())
        self.client.assert_not_called()
        self.cap = {**CAP, "limit": 500}
        self.args.authorize_paid_evaluation = True
        with self.assertRaises(ValueError):
            self.stage("embed")
        self.assertEqual(self.received, [])
        self.assertFalse((self.args.output / "manifest.json").exists())

    def test_bad_manifest_or_altered_query_and_source_block_before_more_payment(self):
        self.export()
        self.args.manifest_sha256 = "0"*64
        with self.assertRaises(ValueError):
            self.stage("review")
        self.args.manifest_sha256 = v.digest(self.args.bundle / "manifest.json")
        for filename in ["usage.jsonl", "queries.json", "vectors.jsonl"]:
            path = self.args.bundle / filename
            raw = path.read_bytes()
            path.write_bytes(raw + b" ")
            with self.assertRaises(ValueError):
                self.stage("review")
            path.write_bytes(raw)
        self.assertEqual(len(self.received), 2)

    def test_hash_alone_cannot_validate_inconsistent_accounting(self):
        self.export()
        path = self.args.bundle / "manifest.json"
        data = json.loads(path.read_bytes())
        for wrong in ({"calls": 3}, {"cost_usd": "0.001"}):
            with self.assertRaises(ValueError):
                v.check_receipt(self.args.bundle, {**data, **wrong}, 2)

    def test_simulated_export_map_and_blind_model_comparison(self):
        self.export()
        with patch.object(v, "build_map", return_value=np.arange(56).reshape(28, 2)):
            self.args.authorize_paid_evaluation = False
            report = self.stage("analyze")
            self.assertEqual(report["points"], 28)
            self.assertEqual(report["summary"][0]["en"], 1)
        self.assertEqual(len(self.received), 2)
        self.args.authorize_paid_evaluation = True
        by_case = []
        for stage in ("review", "baseline"):
            report = self.stage(stage)
            self.assertEqual(report["status"], "needs_human_review")
            cards = json.loads((self.args.output / "cards.json").read_text())
            self.assertEqual(report["cards_sha256"], v.digest(self.args.output / "cards.json"))
            self.assertEqual(report["key_sha256"], v.digest(self.args.output / "private-key.json"))
            mapping = json.loads((self.args.output / "private-key.json").read_text())
            by_case.append({x["case"]: x["comparison_sha256"] for x in mapping.values()})
            self.assertEqual(len(cards), 8)
            self.assertNotIn("openai/", json.dumps(cards))
            self.assertFalse(report["release_authorized"])
        self.assertEqual(by_case[0], by_case[1])
        self.assertEqual([r["model"] for r in self.received],
                         [v.MODEL]*2 + [v.REFLECT]*6 + [v.DAILY]*2 + [v.BASELINE]*8)
        self.assertEqual([r["messages"] for r in self.received[2:10]],
                         [r["messages"] for r in self.received[10:]])
        with self.assertRaises(FileExistsError):
            self.stage("baseline")
        self.assertEqual(len(self.received), 18)
