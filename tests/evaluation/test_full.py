"""Full-size offline drill. No paid model calls, usable vectors or saved answers.

Use PYTHONPATH=apps/api:tests/unit and SNAPSHOTS containing the pinned files.
"""
from argparse import Namespace
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx
from sklearn.feature_extraction.text import HashingVectorizer

from scripts import verify_models as v
from test_review_reflections import answer


class SimulatedEvaluation(unittest.TestCase):
    def test_complete_plan(self):
        self.assertFalse(os.environ.get("OPENROUTER_API_KEY") or os.environ.get("GOSPEL_EVAL_KEY"))
        snapshots = Path(os.environ["SNAPSHOTS"])
        dummy = "simulation/lexical-test-1536"
        transform = HashingVectorizer(n_features=1536, alternate_sign=False, analyzer="char_wb", ngram_range=(3, 4))
        sent = []

        def respond(request):
            self.assertEqual(request.url.host, "openrouter.ai")
            if request.method == "GET":
                self.assertEqual(request.url.path, "/api/v1/key")
                return httpx.Response(200, json=dict(data=dict(
                    limit=20, limit_remaining=20, limit_reset="weekly", include_byok_in_limit=False, byok_usage=0,
                    is_management_key=False, is_provisioning_key=False)))
            body = json.loads(request.content)
            model = body["model"]
            sent.append(model)
            usage = dict(prompt_tokens=5, total_tokens=5, cost=0, is_byok=False)
            if model == dummy:
                self.assertEqual(body["dimensions"], 1536)
                vectors = transform.transform(body["input"]).toarray().tolist()
                return httpx.Response(200, json=dict(model=model, usage=usage, data=[
                    dict(index=i, embedding=vectors[i]) for i in reversed(range(len(vectors)))]))
            self.assertTrue(body["response_format"]["json_schema"]["strict"])
            reply = answer(json.loads(body["messages"][1]["content"]))
            usage.update(total_tokens=10, completion_tokens=5)
            return httpx.Response(200, json=dict(model=model, usage=usage, choices=[
                dict(finish_reason="stop", message=dict(content=reply.model_dump_json()))]))

        client = httpx.Client

        def offline(**kwargs):
            return client(transport=httpx.MockTransport(respond), **kwargs)

        with (tempfile.TemporaryDirectory() as work,
              patch.object(v, "MODEL", dummy), patch.object(v.settings, "openrouter_embed_model", dummy),
              patch.dict(os.environ, GOSPEL_EVAL_KEY="synthetic-key-for-this-test"),
              patch("scripts.eval_provider.httpx.Client", side_effect=offline),
              patch("httpx.HTTPTransport.handle_request", side_effect=AssertionError("External HTTP"))):
            output = Path(work) / "mock"
            result = v.execute(Namespace(stage="full", snapshots=snapshots, output=output,
                                         max_cents=2000, authorize_paid_evaluation=True,
                                         bundle=None, manifest_sha256=None))
            self.assertEqual(sent, [dummy]*61 + [v.REFLECT]*6 + [v.DAILY]*2 + [v.BASELINE]*8)
            self.assertEqual(result["stages"]["analyze"]["points"], 4684)
            self.assertEqual(result["stages"]["analyze"]["thomas_points"], 114)
            self.assertEqual(len(json.loads((output / "blind-cards.json").read_bytes())), 16)
            self.assertEqual(result["calls"], 77)
            self.assertEqual(result["max_cents"], 2000)
            self.assertEqual(result["reserved_cents"], 1082)
            self.assertFalse(result["release_authorized"])

            # The private export survives a killed UMAP process. Only writing is billable on recovery.
            sent.clear()
            recovery = Path(work) / "comparison"
            args = Namespace(stage="compare", snapshots=snapshots, output=recovery, max_cents=2000,
                             authorize_paid_evaluation=True, bundle=output / "embed",
                             manifest_sha256=result["stages"]["embed"]["manifest_sha256"])
            with patch.object(v, "build_map", side_effect=AssertionError("Unexpected map")):
                comparison = v.execute(args)
            self.assertEqual(sent, [v.REFLECT]*6 + [v.DAILY]*2 + [v.BASELINE]*8)
            self.assertEqual(comparison["calls"], 16)
            self.assertEqual(comparison["reserved_cents"], 960)
            self.assertEqual(set(comparison["stages"]), {"review", "baseline"})
            for stage in comparison["stages"].values():
                self.assertEqual(stage["input_manifest_sha256"], args.manifest_sha256)
            self.assertEqual(len(json.loads((recovery / "blind-cards.json").read_bytes())), 16)
            self.assertFalse(comparison["release_authorized"])
            with self.assertRaises(FileExistsError):
                v.execute(args)
            self.assertEqual(len(sent), 16)
