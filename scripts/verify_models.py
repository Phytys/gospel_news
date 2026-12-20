"""Plan, export, measure and review fixed Gospel Lens cases. Default is offline.

Run from the root with PYTHONPATH=apps/api python -m scripts.verify_models.
See docs/VERIFICATION.md for stage boundaries and separate approvals.
"""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import secrets
import sys

import numpy as np

from app.candidate import imported_vectors, input_hash, source_records
from app.embeddings import (
    MAX_BATCH_SIZE, embedding_model_matches, embedding_request, parse_embeddings, validate_vector,
)
from app.ingest_pipeline import WEB_SHA256, THOMAS_ARTICLE_SHA256
from app.openrouter_client import notes_request, parse_notes
from app.prompts_contracts import AskLLMOutput, DailyLLMOutput
from app.prompts_messages import ASK_SYSTEM, DAILY_SYSTEM
from app.services.umap_rebuild import build_map
from app.settings import settings
from scripts.eval_provider import EvaluationBlocked, evaluation_key, paid_run, require
from scripts.eval_retrieval import CASES_SHA256, evaluate, load_cases, query_texts, rank_candidates
from scripts.review_reflections import make_payload, review_card

ROOT = Path(__file__).resolve().parents[1]
MODEL = "openai/text-embedding-3-large"
DIMS = 1536
VERSION = "v1"
REFLECT = "openai/gpt-5.6-terra"
DAILY = "openai/gpt-5.6-sol"
BASELINE = "x-ai/grok-4.3"
# Six editorial cases from GOSPEL_LENS_REVIEW.md plus two shared readings.
# No user-supplied questions, source paths from a manifest or production records.
REVIEWS = [
    ("boundary", "en", "I want to forgive my brother, but I don’t feel safe seeing him."),
    ("rent", "sv", "Jag oroar mig för hyran."),
    ("grief", "en", "My wife died last month. People keep telling me it happened for a reason."),
    ("busy", "sv", "Jag hinner med allt utom dem jag älskar."),
    ("praise", "en", "I’m proud that I helped, and embarrassed that I want credit."),
    ("faith", "sv", "Jag vet inte om jag tror längre."),
    ("daily-grief", None, "grief"),
    ("daily-forgiveness", None, "forgiveness"),
]


def batches(texts):
    batch, size = [], 0
    for text in texts:
        n = len(text.encode())
        if batch and (len(batch) == MAX_BATCH_SIZE or size + n > 16_000):
            yield embedding_request(batch, MODEL, DIMS)
            batch, size = [], 0
        batch.append(text)
        size += n
    if batch:
        yield embedding_request(batch, MODEL, DIMS)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, data):
    with path.open("x", encoding="utf-8") as fp:
        json.dump(data, fp, indent=2, allow_nan=False, ensure_ascii=False)
        fp.write("\n")


def identity(queries):
    return {"model": MODEL, "dimensions": DIMS, "version": VERSION,
            "web_sha256": WEB_SHA256, "thomas_article_sha256": THOMAS_ARTICLE_SHA256,
            "cases_sha256": CASES_SHA256,
            "query_inputs_sha256": hashlib.sha256(json.dumps(queries).encode()).hexdigest()}


def plan(rows, queries, calls):
    return dict(stage="plan", release_authorized=False, provider_calls_made=0,
                sources=dict(Counter(row["chunk_type"] for row in rows)), texts=len(rows),
                query_count=len(queries), **identity(queries),
                embed=dict(calls=calls, reserved_cents=2*calls),
                analyze="Offline retrieval and UMAP. Requires a reviewed export.",
                review=dict(models=[REFLECT, DAILY], calls=len(REVIEWS), reserved_cents=60*len(REVIEWS)),
                baseline=dict(models=[BASELINE], calls=len(REVIEWS), reserved_cents=60*len(REVIEWS)))


def embed(run, folder, rows, queries, requests):
    vectors = folder / "vectors.jsonl"
    count = 0
    with vectors.open("x", encoding="utf-8") as fp:
        for body in requests:
            values = run.send(body, lambda data: parse_embeddings(data, body))
            for vec in values:
                row = rows[count]
                entry = dict(id=str(row["id"]), input_sha256=input_hash(row), model=MODEL,
                             version=VERSION, embedding=vec)
                fp.write(json.dumps(entry, allow_nan=False, separators=(",", ":")) + "\n")
                count += 1
    require(count == len(rows), "Incomplete vector export")
    questions = []
    for body in batches(queries):
        questions.extend(run.send(body, lambda data: parse_embeddings(data, body)))
    write(folder / "queries.json", questions)
    # A partial export has no approval manifest.
    return dict(**identity(queries), vectors_sha256=digest(vectors),
                queries_sha256=digest(folder / "queries.json"), sources=count)


def check_receipt(folder, manifest, calls):
    path = folder / "usage.jsonl"
    require(path.stat().st_size <= 4096*calls, "Oversize provider receipt")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == manifest["usage_sha256"], "Usage log changed")
    entries = [json.loads(line) for line in raw.splitlines()]
    require(len(entries) == manifest["calls"] == calls, "Unexpected number of requests")
    total = Decimal(0)
    for entry in entries:
        cost = Decimal(entry["cost_usd"])
        require(entry["status"] == "validated" and entry["model"] == MODEL
                and embedding_model_matches(MODEL, entry.get("reported_model"))
                and entry["reserved_cents"] == 2 and cost.is_finite() and 0 <= cost*100 <= 2,
                "Invalid embedding usage record")
        total += cost
    require(total == Decimal(manifest["cost_usd"]), "Inconsistent cost")


def read_bundle(folder, approved, rows, queries, calls):
    manifest = folder / "manifest.json"
    require(manifest.stat().st_size <= 16_384, "Oversize manifest")
    raw = manifest.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == approved, "Review the export manifest independently")
    data = json.loads(raw)
    require(data["sources"] == len(rows) and data["stage"] == "embed"
            and all(data[k] == v for k, v in identity(queries).items()), "Wrong export")
    check_receipt(folder, data, calls)
    vectors = folder / "vectors.jsonl"
    require(vectors.stat().st_size <= len(rows)*256_000, "Oversize vector export")
    path = folder / "queries.json"
    require(path.stat().st_size <= len(queries)*256_000, "Oversize query export")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == data["queries_sha256"], "Query export changed")
    values = json.loads(raw)
    require(isinstance(values, list) and len(values) == len(queries), "Incomplete query export")
    return (imported_vectors(vectors, data["vectors_sha256"], rows, as_matrix=True),
            [validate_vector(v, DIMS) for v in values])


def analyze(folder, rows, vectors, cases, query_vectors):
    results = evaluate(rows, vectors, cases, query_vectors[:len(cases)*2])
    rankings = rank_candidates(rows, vectors, query_vectors[-len(REVIEWS):])
    results["editorial_pools"] = {
        case: {kind: [rows[i]["ref_label"] for i in ranking[kind][:k]]
               for kind, k in (("passage", 12 if lang else 16), ("saying", 8 if lang else 12))}
        for (case, lang, _), ranking in zip(REVIEWS, rankings, strict=True)
    }
    write(folder / "retrieval.json", results)
    print(f"Retrieval saved. Starting offline UMAP for {len(rows)} texts.", file=sys.stderr, flush=True)
    xy = np.asarray(build_map(vectors))
    require(xy.shape == (len(rows), 2) and np.isfinite(xy).all()
            and (np.ptp(xy, axis=0) > 0).all(), "Missing or degenerate projection")
    points = {str(r["id"]): point for r, point in zip(rows, xy.tolist(), strict=True)}
    require(len(points) == len(rows), "Duplicate map source")
    write(folder / "map.json", points)
    print(f"Map saved with {len(points)} points.", file=sys.stderr, flush=True)
    return dict(summary=results["summary"], points=len(points),
                thomas_points=sum(r["chunk_type"] == "saying" for r in rows),
                map_sha256=digest(folder / "map.json"), retrieval_sha256=digest(folder / "retrieval.json"),
                status="needs_retrieval_and_map_review")


def prepare_review(rows, vectors, query_vectors, baseline):
    rankings = rank_candidates(rows, vectors, query_vectors[-len(REVIEWS):])
    tasks = []
    for (case, lang, text), ranking in zip(REVIEWS, rankings, strict=True):
        if lang:
            prompt, contract, model = ASK_SYSTEM, AskLLMOutput, REFLECT
            payload = make_payload(rows, ranking, reader=text, language=lang)
        else:
            prompt, contract, model = DAILY_SYSTEM, DailyLLMOutput, DAILY
            payload = make_payload(rows, ranking, theme=text)
        body = notes_request(prompt, payload, contract, BASELINE if baseline else model)
        tasks.append((case, payload, contract, body))
    return tasks


def review(run, folder, tasks):
    cards, key = [], {}
    for case, payload, contract, body in tasks:
        card = run.send(body, lambda data: review_card(payload, parse_notes(data, contract)))
        token = secrets.token_hex(10)
        cards.append(dict(token=token, case=case, **card))
        comparison = {k: body[k] for k in ("messages", "response_format")}
        key[token] = {"model": body["model"], "case": case,
                      "comparison_sha256": hashlib.sha256(json.dumps(comparison, sort_keys=True).encode()).hexdigest()}
    secrets.SystemRandom().shuffle(cards)
    write(folder / "cards.json", cards)
    write(folder / "private-key.json", key)
    return dict(prompt_version="v4", status="needs_human_review", cards=len(cards),
                cards_sha256=digest(folder / "cards.json"), key_sha256=digest(folder / "private-key.json"),
                flagged=sum(bool(card["automated_flags"]) for card in cards))


def combine_reviews(folder, stages):
    """Match frozen inputs, then mix both sets for readers without revealing the models."""
    scenarios = {case: text for case, _, text in REVIEWS}
    comparisons, cards, tokens = {}, [], set()
    for stage in ("review", "baseline"):
        path = folder / stage
        report = stages[stage]
        raw, mapping = (path / "cards.json").read_bytes(), (path / "private-key.json").read_bytes()
        require(hashlib.sha256(raw).hexdigest() == report["cards_sha256"]
                and hashlib.sha256(mapping).hexdigest() == report["key_sha256"], "Review artifacts changed")
        mapping = json.loads(mapping)
        seen = set()
        for card in json.loads(raw):
            token, case = card["token"], card["case"]
            ref = mapping[token]
            require(token not in tokens and case in scenarios and case not in seen and case == ref["case"],
                    "Ambiguous review card")
            comparison = ref["comparison_sha256"]
            require(comparisons.setdefault(case, comparison) == comparison, "Unequal review prompts")
            tokens.add(token)
            seen.add(case)
            cards.append(dict(**card, scenario=scenarios[case]))
        require(seen == scenarios.keys(), "Incomplete comparison")
    secrets.SystemRandom().shuffle(cards)
    write(folder / "blind-cards.json", cards)
    return digest(folder / "blind-cards.json")


def run_stage(stage, folder, args, rows, cases, queries, requests, calls, *, key, pending):
    if stage != "embed":
        vectors, query_vectors = read_bundle(args.bundle, args.manifest_sha256, rows, queries, calls)
    folder.mkdir(mode=0o700, exist_ok=False)
    if stage == "analyze":
        result = analyze(folder, rows, vectors, cases, query_vectors)
    else:
        if stage != "embed":
            tasks = prepare_review(rows, vectors, query_vectors, stage == "baseline")
        count, cents = (calls, 2) if stage == "embed" else (len(tasks), 60)
        with paid_run(folder, count, cents, authorized=args.authorize_paid_evaluation,
                      max_cents=args.max_cents, key=key, pending_cents=pending,
                      full_run=args.stage in ("full", "compare")) as run:
            if stage == "embed":
                result = embed(run, folder, rows, queries, requests)
            else:
                result = review(run, folder, tasks)
            result.update(cost_usd=str(run.cost), calls=count, by_model=run.by_model,
                          usage_sha256=digest(folder / "usage.jsonl"))
    if stage != "embed":
        result["input_manifest_sha256"] = args.manifest_sha256
    result.update(stage=stage, release_authorized=False)
    write(folder / "manifest.json", result)
    return dict(**result, manifest_sha256=digest(folder / "manifest.json"))


def execute(args):
    require(not (settings.provider_enabled or settings.daily_enabled or settings.database_url
                 or settings.openrouter_api_key or settings.maintenance)
            and settings.app_env != "production", "Use an isolated offline evaluation environment")
    require((settings.openrouter_embed_model, settings.openrouter_embed_dimensions,
             settings.embedding_version, settings.prompt_version) == (MODEL, DIMS, VERSION, "v4"),
            "Unexpected model configuration")
    cases = load_cases()
    rows = source_records(args.snapshots / "web.zip", args.snapshots / "mattison.html")
    queries = query_texts(cases) + [case[2] for case in REVIEWS]
    requests = list(batches(row["text"] for row in rows))
    calls = len(requests) + len(list(batches(queries)))
    if args.stage == "plan":
        return plan(rows, queries, calls)

    costs = {"embed": 2*calls, "analyze": 0, "review": 60*len(REVIEWS), "baseline": 60*len(REVIEWS)}
    paired = args.stage in ("full", "compare")
    if args.stage == "compare":
        # A reviewed export already exists. Neither embeddings nor UMAP are part of this run.
        costs = {stage: costs[stage] for stage in ("review", "baseline")}
    reserved = sum(costs.values()) if paired else costs[args.stage]
    if reserved:
        require(args.authorize_paid_evaluation is True and type(args.max_cents) is int
                and reserved <= args.max_cents <= 2000,
                "Explicit paid approval and sufficient budget required. Maximum evaluation budget is 2000 cents")
    if args.stage == "full":
        require(calls <= 61 and len(REVIEWS) == 8 and reserved <= 1082, "Full comparison exceeds the fixed plan")
        require(not args.bundle and not args.manifest_sha256, "A full run starts with a fresh export")
    elif args.stage != "embed":
        require(args.bundle and args.manifest_sha256, "Reviewed export required")
        if args.stage == "compare":
            require(len(REVIEWS) == 8 and reserved == 960, "Unexpected comparison plan")

    require(args.output and args.output.is_absolute(), "Specify a new absolute output directory")
    folder = args.output.resolve()
    require(not args.output.is_symlink() and all(
        p != ROOT and p.name != ".git" and not (p / ".git").is_file() and not (p / ".git/HEAD").exists()
        for p in folder.parents), "Use a private folder outside any Git checkout")
    if folder.exists():
        raise FileExistsError("Output directory exists")
    key = evaluation_key(getattr(args, "prompt_key", False)) if reserved else None
    if not paired:
        return run_stage(args.stage, folder, args, rows, cases, queries, requests, calls, key=key, pending=0)

    # This run is for evaluation only. Publishing or building a database still
    # requires separate review of the exported manifest and source provenance.
    folder.mkdir(mode=0o700, exist_ok=False)
    stages = {}
    pending = reserved
    current = argparse.Namespace(**vars(args))
    for stage, charge in costs.items():
        pending -= charge
        print(f"Starting {stage}", file=sys.stderr, flush=True)
        result = run_stage(stage, folder / stage, current, rows, cases, queries, requests, calls,
                           key=key if charge else None, pending=pending)
        stages[stage] = result
        if stage == "embed":
            current.bundle = folder / stage
            current.manifest_sha256 = result["manifest_sha256"]
    total = sum(Decimal(r.get("cost_usd", "0")) for r in stages.values())
    require(total * 100 <= reserved, "Overall reservation exceeded")
    report = dict(stage=args.stage, status="needs_human_review", release_authorized=False,
                  max_cents=args.max_cents, reserved_cents=reserved, reported_cost_usd=str(total),
                  calls=sum(r.get("calls", 0) for r in stages.values()),
                  blind_cards_sha256=combine_reviews(folder, stages), stages=stages)
    write(folder / "summary.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--snapshots", type=Path, required=True)
    parser.add_argument("--stage", choices=("plan", "embed", "analyze", "review", "baseline", "compare", "full"),
                        default="plan")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--max-cents", type=int)
    parser.add_argument("--prompt-key", action="store_true", help="Read a dedicated key from a private terminal")
    parser.add_argument("--authorize-paid-evaluation", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(execute(args), indent=2))
    except EvaluationBlocked as exc:
        print(f"Stopped {args.stage}. {exc}.", file=sys.stderr)
        return 1
    except Exception as exc:
        # Never echo HTTP bodies, Pydantic inputs, credentials or private paths.
        print(f"Stopped {args.stage} ({type(exc).__name__}). No approval. Check inputs and private usage log.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
