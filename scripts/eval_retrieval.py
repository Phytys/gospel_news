"""Offline EN/SV candidate retrieval for synthetic cases, with an optional E5 replay.

From a clean checkout use Python 3.12 with the locked API dependencies. The E5
CLI also needs onnxruntime==1.32.0 and tokenizers==0.22.2 in a separate test
environment. Keep both pinned publisher files in SNAPSHOTS. Save the two model
assets listed in docs/evidence/e5.json together in E5_DIR using their basenames.
No downloads, database connections, provider requests or vector exports.

PYTHONPATH=apps/api python scripts/eval_retrieval.py --snapshots "$SNAPSHOTS" --model-dir "$E5_DIR"
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np

CASES = Path(__file__).resolve().parents[1] / "tests/fixtures/retrieval_cases.json"
CASES_SHA256 = "886bc48ca94c73ffd5d4561f83ab6a83ac38981d8f508c817cf21f9c5c79d96d"
LANGUAGES = ("en", "sv")
TOP_K = {"saying": 8, "passage": 12}  # Reflect defaults
E5_MODEL = "intfloat/multilingual-e5-small"
E5_COMMIT = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
E5_FILES = {
    "onnx/model_qint8_avx512_vnni.onnx": "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88",
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}


def load_cases() -> list[dict]:
    data = CASES.read_bytes()
    if hashlib.sha256(data).hexdigest() != CASES_SHA256:
        raise ValueError("Unverified retrieval benchmark")
    cases = json.loads(data)
    if (len(cases) != 15 or len({c["id"] for c in cases}) != len(cases)
            or Counter(c["group"] for c in cases) != {"direct": 9, "life": 6}
            or any(not c["saying"] and not c["passage"] for c in cases)
            or any(not text.strip() for text in query_texts(cases))):
        raise ValueError("Invalid retrieval benchmark")
    return cases


def query_texts(cases: list[dict]) -> list[str]:
    return [case[language] for case in cases for language in LANGUAGES]


def _matrix(values) -> np.ndarray:
    matrix = np.asarray(values)
    if matrix.ndim != 2 or not matrix.size or matrix.dtype.kind not in "iuf":
        raise ValueError("Expected a numeric embedding matrix")
    matrix = matrix.astype(np.float32, copy=False)
    if not np.isfinite(matrix).all() or not matrix.any(axis=1).all():
        raise ValueError("Expected nonzero finite vectors")
    return matrix


def rank_candidates(rows, vectors, query_vectors) -> list[dict[str, list[int]]]:
    """Rank active passage and saying row indexes separately for each query.

    Inputs follow source_records and query_texts order. Do not normalize here,
    because pgvector orders by L2. Exact ties use source order in this replay.
    """
    sources, queries = _matrix(vectors), _matrix(query_vectors)
    if sources.shape != (len(rows), queries.shape[1]):
        raise ValueError("Source count or embedding dimensions differ")
    rankings = [{} for _ in queries]
    for kind, tradition in (("saying", "thomas"), ("passage", "canonical")):
        ix = [i for i, row in enumerate(rows)
              if row["chunk_type"] == kind and row["tradition"] == tradition and row["is_active"] is True]
        if not ix or len({rows[i]["ref_label"] for i in ix}) != len(ix):
            raise ValueError("Empty or ambiguous candidate pool")
        pool = sources[ix]
        for ranking, query in zip(rankings, queries, strict=True):
            with np.errstate(over="raise"):
                distances = np.sum((pool - query) ** 2, axis=1)
            ranking[kind] = np.asarray(ix)[np.argsort(distances, kind="stable")].tolist()
    return rankings


def evaluate(rows, vectors, cases, query_vectors) -> dict:
    """Count queries with at least one preselected reference in the candidate pool."""
    if len(query_vectors) != len(query_texts(cases)):
        raise ValueError("Missing or unexpected query vectors")
    rankings = rank_candidates(rows, vectors, query_vectors)
    results = []
    summary = {}
    for kind, k in TOP_K.items():
        for n, case in enumerate(cases):
            targets = case[kind]
            if not targets:
                continue
            group = case["group"]
            counts = summary.setdefault((group, kind), dict(group=group, kind=kind, k=k, total=0, en=0, sv=0))
            counts["total"] += 1
            record = dict(id=case["id"], group=group, kind=kind, k=k, targets=targets)
            for i, language in enumerate(LANGUAGES):
                labels = [rows[j]["ref_label"] for j in rankings[2*n+i][kind]]
                # A missing target must fail the benchmark even if a different target hit.
                rank = min(labels.index(ref) + 1 for ref in targets)
                record[language] = dict(rank=rank, top=labels[:k])
                counts[language] += int(rank <= k)
            results.append(record)
    return dict(summary=list(summary.values()), results=results)


def _checked_asset(folder: Path, name: str) -> bytes:
    data = (folder / Path(name).name).read_bytes()
    if hashlib.sha256(data).hexdigest() != E5_FILES[name]:
        raise ValueError(f"Unverified E5 asset {name}")
    return data


def _embed_e5(model, tokenizer, texts):
    encoded = tokenizer.encode_batch(texts)
    order = sorted(range(len(texts)), key=lambda n: len(encoded[n].ids))
    if len(encoded[order[-1]].ids) > 512:
        raise ValueError("E5 input would truncate")
    vectors = np.empty((len(order), 384), dtype=np.float32)
    # Dynamic quantization can depend on batch composition. Preserve ordering.
    for start in range(0, len(order), 16):
        ix = order[start:start+16]
        data = np.full((len(ix), len(encoded[ix[-1]].ids)), tokenizer.token_to_id("<pad>"), dtype=np.int64)
        mask = np.zeros_like(data)
        for pos, index in enumerate(ix):
            ids = encoded[index].ids
            data[pos, :len(ids)] = ids
            mask[pos, :len(ids)] = 1
        hidden, = model.run(["last_hidden_state"], {
            "input_ids": data, "attention_mask": mask, "token_type_ids": np.zeros_like(data),
        })
        mean = (hidden * mask[..., None].astype(np.float32)).sum(axis=1) / mask.sum(axis=1)[:, None]
        vectors[ix] = mean / np.linalg.norm(mean, axis=1, keepdims=True)
    if not np.allclose(np.linalg.norm(vectors, axis=1), 1):
        raise ValueError("Invalid E5 output")
    return vectors


def replay_e5(snapshots: Path, model_dir: Path) -> dict:
    import onnxruntime as ort
    import tokenizers
    from app.candidate import source_records
    from app.ingest_pipeline import WEB_SHA256

    ort.disable_telemetry_events()
    rows = source_records(snapshots / "web.zip", snapshots / "mattison.html")
    cases = load_cases()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    options.inter_op_num_threads = 1
    options.log_severity_level = 3
    model = ort.InferenceSession(_checked_asset(model_dir, "onnx/model_qint8_avx512_vnni.onnx"),
                                 options, providers=["CPUExecutionProvider"])
    tokenizer = tokenizers.Tokenizer.from_str(_checked_asset(model_dir, "tokenizer.json").decode())
    tokenizer.no_truncation()
    tokenizer.no_padding()
    vectors = _embed_e5(model, tokenizer, ["passage: " + r["text"] for r in rows])
    queries = _embed_e5(model, tokenizer, ["query: " + text for text in query_texts(cases)])
    return {
        "scope": "Offline E5 experiment only. No OpenRouter model, pgvector, map or reflection tested.",
        "model": E5_MODEL, "revision": E5_COMMIT, "dimensions": vectors.shape[1],
        "assets": f"https://huggingface.co/{E5_MODEL}/tree/{E5_COMMIT}",
        "versions": {"numpy": np.__version__, "onnxruntime": ort.__version__, "tokenizers": tokenizers.__version__},
        "sources": len(rows), "by_kind": dict(Counter(r["chunk_type"] for r in rows)), "queries": len(queries),
        "sha256": {
            **E5_FILES, "web.zip": WEB_SHA256, "mattison.html": hashlib.sha256(
                (snapshots / "mattison.html").read_bytes()
            ).hexdigest(),
            "retrieval_cases.json": CASES_SHA256,
            "corpus_f32le": hashlib.sha256(vectors.astype("<f4").tobytes()).hexdigest(),
            "queries_f32le": hashlib.sha256(queries.astype("<f4").tobytes()).hexdigest(),
        },
        "metric": "One hit per query if any listed target ranks 1 through k by L2 within its kind. Verse rows excluded.",
        "limitations": [
            "Small synthetic sample. Other passages may also be relevant. A hit does not measure final answer quality.",
            "One case may have targets in both pools. Everyday cases have only Gospel passage targets.",
            "CPU kernels and rounding can change vector hashes or close ranks. Exact ties use source order.",
        ],
        **evaluate(rows, vectors, cases, queries),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshots", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(replay_e5(args.snapshots, args.model_dir), indent=2, allow_nan=False))
