"""Offline import identity and integrity requirements, with no live credentials."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app import candidate
from app.settings import settings


class CandidateInputs(unittest.TestCase):
    def test_explicit_id_order_and_provenance(self):
        rows = [dict(id="a", text="First"), dict(id="b", text="Second")]
        records = [dict(id=row["id"], model="test/v", version="v1",
                        input_sha256=candidate.input_hash(row), embedding=[i, 1.0])
                   for i, row in enumerate(rows)]
        with (tempfile.TemporaryDirectory() as folder, patch.object(candidate, "TOTAL", 2),
              patch.multiple(settings, openrouter_embed_model="test/v", openrouter_embed_dimensions=2,
                             embedding_version="v1")):
            path = Path(folder) / "vectors.jsonl"

            def check(batch, digest=None, *, compact=False):
                raw = "".join(json.dumps(item) + "\n" for item in batch).encode()
                path.write_bytes(raw)
                return candidate.imported_vectors(path, digest or sha256(raw).hexdigest(), rows, as_matrix=compact)

            self.assertEqual(check(records[::-1]), [[0, 1], [1, 1]])
            self.assertEqual(check(records[::-1], compact=True).tolist(), [[0, 1], [1, 1]])
            with self.assertRaises(ValueError):
                check(records, "f" * 64, compact=True)
            with self.assertRaises(ValueError):
                check(records, "f" * 64)
            with self.assertRaises(ValueError):
                check(records[:1])
            for bad in ({"model": "other"}, {"version": "outdated"}, {"id": "a"}, {"id": "unknown"},
                        {"input_sha256": records[0]["input_sha256"]}, {"embedding": [0, 0]}):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    check([records[0], {**records[1], **bad}])

    def test_only_local_explicit_identified_targets(self):
        suffix = "ab" * 8
        name = "gospel_candidate_" + suffix
        target = candidate.Target(name, "gospel-lens-local:" + suffix)
        for url in (f"postgresql+asyncpg://gospel_builder@host/{name}",
                    f"postgresql+asyncpg://gospel_api@/{name}?host=/nonexistent",
                    "postgresql+asyncpg://gospel_builder@/old?host=/nonexistent",
                    f"postgresql+asyncpg://gospel_builder@/{name}?host=remote"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                target.validate(url)
