"""Provider and projection boundaries. No network, database or JIT compilation."""

import unittest
from unittest.mock import patch

import httpx
import numpy as np

from app.embeddings import embed_text, embed_texts, validate_vector
from app.services.umap_rebuild import build_map
from app.settings import settings


class VectorValidation(unittest.TestCase):
    def test_float_conversion_preserves_magnitude(self):
        result = validate_vector([0, -3, 4], 3)
        self.assertEqual(result, [0.0, -3.0, 4.0])
        self.assertTrue(all(type(x) is float for x in result))

    def test_reject_invalid_vectors(self):
        for vector, dimensions in [
            ([], 0), ([1], True), ([1], 1.0), ([1], 2), ("12", 2), (None, 2),
            ([False, 1], 2), ([True, 1], 2), (["3", 1], 2), ([1, {}], 2),
            ([0, -0.0], 2), ([1, float("nan")], 2), ([float("-inf")], 1),
            ([10**400], 1), ([1e300], 1), ([1e-300], 1),
        ]:
            with self.subTest(vector=vector, dimensions=dimensions), self.assertRaises(ValueError):
                validate_vector(vector, dimensions)


class ProviderVectors(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.multiple(
            settings, openrouter_embed_dimensions=2, openrouter_embed_model="fixture/model",
            provider_enabled=True, maintenance=False,
            openrouter_api_key="test-key", openrouter_base_url="https://provider.test/v1",
        ))
        self.client = self.enterContext(patch("app.embeddings.httpx.AsyncClient"))
        self.post = self.client.return_value.__aenter__.return_value.post

    def respond(self, data, status=200):
        self.post.return_value = httpx.Response(
            status, request=httpx.Request("POST", "https://provider.test/v1/embeddings"), json=data
        )

    async def test_return_in_input_order_and_use_configured_request(self):
        self.respond({"model": "fixture/model",
                      "data": [{"index": 1, "embedding": [3, 4]}, {"index": 0, "embedding": [1, 2]}]})
        self.assertEqual(await embed_texts(["A", "B"]), [[1, 2], [3, 4]])
        self.assertEqual(self.post.call_args.args[0], "https://provider.test/v1/embeddings")
        self.assertEqual(self.post.call_args.kwargs["json"], {
            "input": ["A", "B"], "dimensions": 2, "model": "fixture/model",
            "provider": {"allow_fallbacks": False, "max_price": {"prompt": 1, "request": 0}},
        })
        self.assertEqual(self.client.call_args.kwargs["timeout"], 20.0)
        self.assertIs(self.client.call_args.kwargs["follow_redirects"], False)

    async def test_single_vector_and_redirect(self):
        self.respond({"model": "fixture/model", "data": [{"index": 0, "embedding": [1, 2]}]})
        self.assertEqual(await embed_text("A"), [1.0, 2.0])
        self.respond({}, 307)
        with self.assertRaises(httpx.HTTPStatusError):
            await embed_text("A")

    async def test_accept_only_the_requested_embedding_model_and_exact_native_name(self):
        data = [{"index": 0, "embedding": [1, 2]}]
        native = "text-embedding-3-large"
        with patch.object(settings, "openrouter_embed_model", "openai/" + native):
            for name in (native, "openai/" + native):
                self.respond({"model": name, "data": data})
                self.assertEqual(await embed_text("A"), [1.0, 2.0])
            self.respond({"data": data})
            with self.assertRaisesRegex(ValueError, "model"):
                await embed_text("A")
            for name in (None, "", 42, [native], "text-embedding-3-small", "other/" + native,
                         native + "-extra", native + " ", "openai/" + native + ":free"):
                self.respond({"model": name, "data": data})
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, "model"):
                    await embed_text("A")
        self.respond({"model": native, "data": data})
        with self.assertRaisesRegex(ValueError, "model"):
            await embed_text("A")

    async def test_reject_partial_or_malformed_batch(self):
        a = {"index": 0, "embedding": [1, 2]}
        b = {"index": 1, "embedding": [3, 4]}
        responses = [None, {}, {"data": None}, {"data": [a]}, {"data": [a, b, b]},
                     {"data": [a, a]}, {"data": [a, None]}, {"data": [a, {}]},
                     {"data": [a, b], "model": "unexpected"}]
        for index in (-1, 2, 1.0, True, "1", None):
            responses.append({"data": [a, {**b, "index": index}]})
        for vector in (None, [False, 1], [1], [1, 2, 3], [0, 0], ["1", 1]):
            responses.append({"data": [a, {**b, "embedding": vector}]})
        for response in responses:
            with self.subTest(response=response), self.assertRaises(ValueError):
                self.respond({"model": "fixture/model", **response} if isinstance(response, dict) else response)
                await embed_texts(["a", "b"])

    async def test_reject_invalid_inputs_before_sending(self):
        for texts in ([], "a", [" "], ["a", False], ["a"] * 129):
            with self.subTest(texts=texts), self.assertRaises(ValueError):
                await embed_texts(texts)
        with patch.object(settings, "openrouter_embed_dimensions", 0), self.assertRaises(ValueError):
            await embed_text("a")
        self.post.assert_not_called()

    async def test_disabled_provider_never_makes_a_request(self):
        for field, value in (("maintenance", True), ("provider_enabled", False), ("openrouter_api_key", "")):
            with self.subTest(field=field), patch.object(settings, field, value), self.assertRaises(RuntimeError):
                await embed_text("A")
        self.client.assert_not_called()


class OfflineMap(unittest.TestCase):
    vectors = [[i, i + 1] for i in range(12)]

    @patch("app.services.umap_rebuild._project")
    def test_correct_order(self, project):
        project.return_value = np.array(self.vectors, dtype=np.float32)
        result = build_map(self.vectors)
        np.testing.assert_array_equal(project.call_args.args[0], self.vectors)
        self.assertEqual(result, [tuple(v) for v in self.vectors])
        self.assertTrue(all(type(x) is float for point in result for x in point))

    @patch("app.services.umap_rebuild._project")
    def test_compact_matrix_validated_before_projection_without_copy(self, project):
        matrix = np.asarray(self.vectors, dtype=np.float32)
        for bad in (matrix.ravel(), matrix.astype(bool), matrix.astype(float), matrix[:3],
                    np.full_like(matrix, np.nan), np.full_like(matrix, np.inf), np.zeros_like(matrix)):
            with self.assertRaises(ValueError):
                build_map(bad)
        project.assert_not_called()
        project.return_value = matrix
        self.assertEqual(build_map(matrix), [tuple(v) for v in self.vectors])
        self.assertIs(project.call_args.args[0], matrix)

    @patch("app.services.umap_rebuild._project")
    def test_invalid_input_never_reaches_umap(self, project):
        for rows in ([], self.vectors[:2], [None] * 10, [[1]] * 10001, [[1] * 4000] * 6000,
                     self.vectors + [[1]], self.vectors + [[0, 0]], self.vectors + [[True, 1]]):
            with self.subTest(rows=len(rows)), self.assertRaises(ValueError):
                build_map(rows)
        project.assert_not_called()

    @patch("app.services.umap_rebuild._project")
    def test_reject_invalid_projection(self, project):
        for xy in (np.zeros((11, 2)), np.zeros((12, 3)), np.zeros((12, 2), dtype=bool),
                   np.full((12, 2), np.nan), np.full((12, 2), np.inf), np.full((12, 2), 1e20)):
            project.return_value = xy
            with self.assertRaises(ValueError):
                build_map(self.vectors)
