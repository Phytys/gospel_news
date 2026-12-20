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


CAP = {"limit": 5, "limit_remaining": 5, "limit_reset": None, "include_byok_in_limit": True,
       "is_management_key": False, "is_provisioning_key": False}


class SpendingGuards(unittest.TestCase):
    def test_full_comparison_accepts_weekly_key_and_still_checks_budget_and_role(self):
        key = dict(CAP, limit=20, limit_remaining=20, limit_reset="weekly",
                   include_byok_in_limit=False, byok_usage=0)
        verify_cap(key, 1082, 2000, full_run=True)
        verify_cap(dict(key, limit_remaining=10.82), 1082, 2000, full_run=True)
        for field, value in (("limit", 20.01), ("limit_remaining", 10.81), ("limit", None),
                             ("is_management_key", True), ("is_provisioning_key", True),
                             ("limit_reset", "unknown"), ("include_byok_in_limit", None),
                             ("byok_usage", 1)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_cap({**key, field: value}, 1082, 2000, full_run=True)
        with self.assertRaises(ValueError):
            verify_cap(key, 1082, 1100, full_run=True)

    def test_explicit_capped_nonrenewing_key(self):
        verify_cap(CAP, 480, 500)
        for key, value in [("limit", 6), ("limit", -1), ("limit", True), ("limit", None),
                           ("limit_remaining", 4), ("limit_remaining", 5.01),
                           ("limit_remaining", float("inf")), ("limit_remaining", float("nan")),
                           ("limit_reset", "monthly"), ("include_byok_in_limit", False),
                           ("is_management_key", True), ("is_provisioning_key", True)]:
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
        for bad in [{"model": v.MODEL, "usage": dict(metered, is_byok=True)},
                    {"model": "other", "usage": metered}, {"usage": {}}, {"usage": {"cost": .03}},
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

    def test_native_embedding_label_records_both_names_and_keeps_canonical_identity(self):
        body = next(v.batches(["test passage"]))
        payload = dict(model="text-embedding-3-large",
                       usage=dict(prompt_tokens=1000, total_tokens=1000, cost=0.00013),
                       data=[dict(index=0, embedding=[1] + [0]*1535)])
        with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json=payload))) as client:
            log = io.StringIO()
            run = Run(client, log, 1, 2)
            vectors = run.send(body, lambda data: v.parse_embeddings(data, body))
            self.assertEqual(len(vectors[0]), 1536)
            entry = json.loads(log.getvalue())
            self.assertEqual((entry["model"], entry["reported_model"]), (v.MODEL, payload["model"]))
            self.assertEqual(entry["cost_usd"], "0.00013")
            self.assertEqual(run.by_model[v.MODEL]["calls"], 1)

    def test_unconfirmed_model_stops_once_with_safe_diagnostics(self):
        for fields, reason in [({}, "missing"), ({"model": None}, "invalid"),
                               ({"model": "openai/text-embedding-3-small"}, "mismatch"),
                               ({"model": "secret echo\nprivate"}, "mismatch")]:
            payload = dict(usage=dict(prompt_tokens=1, total_tokens=1, cost=0.001), **fields)
            with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json=payload))) as client:
                log = io.StringIO()
                run = Run(client, log, 1, 2)
                with self.assertRaises(ValueError):
                    run.send(next(v.batches(["private"])), lambda data: self.fail("unexpected vector"))
                entry = json.loads(log.getvalue())
                self.assertEqual((entry["model_check"], run.remaining), (reason, 0))
                self.assertNotIn("secret", log.getvalue())
                self.assertNotIn("private", log.getvalue())
                if fields.get("model") == "openai/text-embedding-3-small":
                    self.assertEqual(entry["reported_model"], fields["model"])

    def test_chat_snapshot_must_match_the_requested_model(self):
        payload = dict(model="openai/gpt-5.6-sol-20260709", choices=[dict(finish_reason="stop")],
                       usage=dict(prompt_tokens=1, total_tokens=2, completion_tokens=1, cost=0.001))
        with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json=payload))) as client:
            run = Run(client, io.StringIO(), 2, 60)
            run.send({"model": v.DAILY}, lambda data: data)
            with self.assertRaisesRegex(ValueError, "Unexpected model"):
                run.send({"model": v.REFLECT}, lambda data: data)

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
            result["model"] = "text-embedding-3-large"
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

    def test_interrupted_map_reuses_export_without_key_or_network(self):
        self.export()
        self.args.authorize_paid_evaluation = False
        self.client.reset_mock()
        with patch.object(v, "evaluation_key", side_effect=AssertionError("Unexpected key request")):
            with patch.object(v, "build_map", side_effect=InterruptedError), self.assertRaises(InterruptedError):
                self.stage("analyze")
            partial = self.args.output / "retrieval.json"
            original = partial.read_bytes()
            self.assertFalse((self.args.output / "map.json").exists())
            with self.assertRaises(FileExistsError):
                self.stage("analyze")
            self.args.output = self.base / "recovered-analysis"
            with patch.object(v, "build_map", return_value=np.arange(56).reshape(28, 2)) as project:
                report = v.execute(self.args)
            self.assertEqual(project.call_args.args[0].dtype, np.float32)
            self.assertEqual(report["points"], 28)
            self.assertEqual(report["input_manifest_sha256"], self.args.manifest_sha256)
            self.assertEqual(original, partial.read_bytes())
            self.assertEqual(original, (self.args.output / "retrieval.json").read_bytes())
        self.client.assert_not_called()

    def test_compare_requires_new_approval_verified_export_and_total_headroom(self):
        self.export()
        self.args.max_cents = 2000
        self.args.authorize_paid_evaluation = False
        self.client.reset_mock()
        with patch.object(v, "evaluation_key") as key, self.assertRaises(ValueError):
            self.stage("compare")
        key.assert_not_called()
        self.args.authorize_paid_evaluation = True
        with patch.object(self.args, "manifest_sha256", "0"*64), self.assertRaises(ValueError):
            self.stage("compare")
        self.client.assert_not_called()
        self.args.output = self.base / "short"
        self.cap = dict(CAP, limit=20, limit_remaining=9.59)
        with self.assertRaises(ValueError):
            v.execute(self.args)
        self.assertEqual([body["model"] for body in self.received], [v.MODEL]*2)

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

    def full(self):
        self.args.max_cents = 1100
        self.args.authorize_paid_evaluation = True
        self.cap = dict(CAP, limit=11, limit_remaining=11)
        return self.stage("full")

    def test_single_hidden_prompt_and_blind_output(self):
        self.args.prompt_key = True
        dummy_key = "private-evaluation-key-test"
        with (patch.dict(os.environ, GOSPEL_EVAL_KEY=""),
              patch("sys.stdin.isatty", return_value=True),
              patch("sys.stderr.isatty", return_value=True),
              patch("getpass.getpass", return_value=dummy_key) as prompt,
              patch.object(v, "build_map", return_value=np.arange(56).reshape(28, 2))):
            report = self.full()
        prompt.assert_called_once()
        self.assertEqual(self.client.call_count, 3)
        self.assertEqual(report["calls"], 18)
        self.assertEqual(report["reserved_cents"], 964)  # two tiny embedding batches plus sixteen generations
        self.assertEqual(report["reported_cost_usd"], "0.018")
        totals = report["stages"]["review"]["by_model"]
        self.assertEqual(totals[v.REFLECT]["calls"], 6)
        self.assertEqual(totals[v.DAILY]["cost_usd"], "0.002")
        self.assertEqual(report["stages"]["baseline"]["by_model"][v.BASELINE]["total_tokens"], 192)
        self.assertFalse(report["release_authorized"])
        self.assertEqual(json.loads((self.args.output / "summary.json").read_bytes()), report)
        cards = json.loads((self.args.output / "blind-cards.json").read_bytes())
        self.assertEqual(len(cards), 16)
        self.assertEqual(len({card["token"] for card in cards}), 16)
        for name, lang, text in v.REVIEWS:
            self.assertEqual([card["scenario"] for card in cards if card["case"] == name], [text, text])
        for path in self.args.output.rglob("*"):
            if path.is_file():
                self.assertNotIn(dummy_key.encode(), path.read_bytes())
        self.assertNotIn(dummy_key, json.dumps(report))
        for model in (v.BASELINE, v.REFLECT, v.DAILY):
            self.assertNotIn(model, json.dumps(cards))

        with self.assertRaises(FileExistsError):
            self.full()
        self.assertEqual(len(self.received), 18)

    def test_insecure_terminal_never_falls_back_to_echo(self):
        self.args.prompt_key = True
        with (patch.dict(os.environ, GOSPEL_EVAL_KEY=""),
              patch("sys.stdin.isatty", return_value=False),
              patch("getpass.getpass") as prompt, self.assertRaises(ValueError)):
            self.full()
        prompt.assert_not_called()
        self.client.assert_not_called()

    def test_full_rejects_excess_cap_or_short_reservation_before_key_read(self):
        self.args.authorize_paid_evaluation = True
        with patch.object(v, "evaluation_key") as key:
            for cents in (2001, 963, -1, None):
                self.args.max_cents = cents
                with self.assertRaises(ValueError):
                    self.stage("full")
            key.assert_not_called()
        self.client.assert_not_called()

    def test_first_preflight_requires_budget_for_both_competitors(self):
        self.args.authorize_paid_evaluation = True
        self.args.max_cents = 1100
        self.cap = dict(CAP, limit=11, limit_remaining=9.63)
        with self.assertRaises(ValueError):
            self.stage("full")
        self.assertEqual(self.received, [])

    def test_second_preflight_stops_before_generation_if_headroom_changes(self):
        def changed(*args):
            self.cap["limit_remaining"] = 9.59
            return np.arange(56).reshape(28, 2)
        with patch.object(v, "build_map", side_effect=changed), self.assertRaises(ValueError):
            self.full()
        self.assertEqual([b["model"] for b in self.received], [v.MODEL]*2)
        self.assertFalse((self.args.output / "summary.json").exists())
        self.assertFalse((self.args.output / "baseline").exists())
