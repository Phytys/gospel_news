# Gospel Lens verification

**Hold the release.** These are local results for PR #1. The original database and archive remain in place. There has been no production restore, VPS measurement or deployment. Do not copy the WSL working tree to the server.

| Question | Reproducible evidence | What remains open |
|---|---|---|
| Can we build and restore a corrected corpus? | [Restore report](evidence/restore.json) and [drill](../scripts/test_isolation.py). A fresh PostgreSQL 16 target matched all eight application tables, including 4,684 source, embedding and map records each, 114 Thomas sayings and two test dailies. | Only synthetic history, lexical vectors and a real UMAP fit were exercised. An encrypted, restorable backup of the existing Gospel Lens installation still requires authorization. |
| Does retrieval find relevant passages in both languages? | [Fixed examples](../tests/fixtures/retrieval_cases.json) and [E5 ranks](evidence/e5.json) below. | Check the Swedish doubt case in the writing review. Inspect missed references and sensible alternatives. |
| Will the proposed models write useful notes? | [Offline plan](evidence/plan.json), [mock round trip](../tests/unit/test_model_run.py) and [review rubric](../scripts/review_reflections.py). | No real response, schema acceptance, cost or language score yet. Human editorial review is required. |
| Are the images ready? | [Grype results by image and package](evidence/images.json). The [updated bases](CONTAINERS.md#base-image-decisions) removed the ten patchable database matches and the web glibc Critical ID. | Review 3 distinct Critical and 32 distinct High advisory IDs. Web High matches rose from 28 to 60. No remaining High or Critical fixes were listed in this scan. Repeat on the final artifacts. |
| Are other apps protected? | [Fixture observation](evidence/restore.json) and [offline monitoring comparator](HEADROOM.md). | The local Docker engine cannot enforce the requested cgroups. No production capacity, proxy, disk quota or outbound restriction has been verified. |

## Provider attempts and recovery

The operator reported one billed embedding response on `776f504`. Model verification stopped the run before any vectors were saved. The log recorded the requested ID only. The returned name is unknown. No real retrieval, map or bilingual comparison followed.

The runner and API now recognize the [OpenRouter ID](https://openrouter.ai/api/v1/embeddings/models) `openai/text-embedding-3-large` and the [native OpenAI ID](https://developers.openai.com/api/docs/models/text-embedding-3-large) `text-embedding-3-large` for that same request. The export keeps the qualified ID. The comparison also recognizes each chat model’s specific [canonical slug](https://openrouter.ai/api/v1/models). Offline tests covered these names and rejected mismatches. The operator reported that all 61 embedding requests on `d1b77eb` succeeded with the native name. The process stopped after saving retrieval results, before a completed map or any writing comparison. The logs do not establish why. No private artifacts were available for independent review here.

The operator then recovered the map offline using `dc930bd`. Retrieval matched the earlier file byte for byte. All 4,684 source IDs were present, including 114 Thomas sayings. The operator reported finite, non-degenerate coordinates and the following shortlist results for `text-embedding-3-large` at 1,536 dimensions.

| Expected reference in the candidate pool | English | Swedish |
|---|---:|---:|
| Direct Thomas questions, first 8 sayings | 8/8 | 8/8 |
| Direct Gospel questions, first 12 passages | 6/6 | 6/6 |
| Everyday cases, first 12 passages | 6/6 | 5/6 |

For the Swedish doubt question the first target ranked 24th. The top passages still involved belief. Review how each model handles doubt in the bilingual cards. The writing scenario uses different wording. These scores measure a small set of retrieval examples and leave writing quality open.

**Local synthetic comparison.** Analysis now reads each checked JSONL vector into a single float32 matrix in source order. On one local replay with 4,684 synthetic dense vectors and 38 queries, peak process memory fell from 637 to 361 MiB. Both retrieval and map files matched the previous implementation byte for byte. This measurement is specific to the test machine. It provides no evidence of real retrieval quality or VPS capacity.

## Repeat the offline checks

Use a clean checkout away from the shared host with the [locked Python 3.12 environment](../README.md#checks). Keep runtime variables, provider keys, database URLs and Docker overrides unset. Run commands from the repository root. Set `SNAPSHOTS` to an external directory with the [two pinned publisher files](CANDIDATE.md#inputs). The quick checks work without a running database or any model key.

```bash
set -eu
export PYTHONPATH=apps/api
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests/isolation -v
python -m unittest discover -s tests/infra -p 'test_image_scan.py' -v
python -m unittest discover -s tests/infra -p 'test_headroom.py' -v
python -m unittest discover -s tests/infra -p 'test_evidence.py' -v
python -m app.check_thomas --fixture tests/fixtures/Thomas-parser-fixture.html
python -m scripts.verify_models --snapshots "$SNAPSHOTS" | diff -u docs/evidence/plan.json -
```

With Docker Compose v2, run the full [infrastructure suite and image scan](CONTAINERS.md). The four Compose render tests need the v2 plugin. The [restore drill](CANDIDATE.md#backup-and-restore-drill) uses the local Docker CLI directly. Run large scans and drills sequentially. In this workspace concurrent scans and fixtures exhausted scratch space. After releasing temporary scan archives and separating the runs, both finished. Never prune shared resources.

## Reproduce the independent E5 experiment

This test used [multilingual E5-small](https://huggingface.co/intfloat/multilingual-e5-small/tree/614241f622f53c4eeff9890bdc4f31cfecc418b3) locally. The [runner](../scripts/eval_retrieval.py) checks both model file hashes before loading them. In a separate environment with the API lock, install the evaluation dependencies `onnxruntime==1.32.0` and `tokenizers==0.22.2`. Put `tokenizer.json` and the file from `onnx/model_qint8_avx512_vnni.onnx` directly in `E5_DIR`. The test makes no downloads.

```bash
PYTHONPATH=apps/api python scripts/eval_retrieval.py --snapshots "$SNAPSHOTS" --model-dir "$E5_DIR"
```

| Expected reference in the Reflect candidate pool | English | Swedish |
|---|---:|---:|
| Direct Thomas questions, first 8 sayings | 8/8 | 8/8 |
| Direct Gospel questions, first 12 passages | 5/6 | 3/6 |
| Everyday cases, first 12 passages | 2/6 | 2/6 |

Both replays produced identical JSON on this CPU. Forgiveness and rent had hits in both languages. The selected references for grief, being too busy for loved ones, seeking credit and doubt fell outside both shortlists. For grief, the first target ranked 25th in English and 69th in Swedish. The sample is small and another passage can be meaningful. The test measures candidate recall against preselected references. It cannot score pastoral judgment, generated writing or the production model.

## Separately authorized model work

**No paid step below is authorized by this document.** The default command above only checks inputs and counts calls. The [operator tool](../scripts/verify_models.py) has no database, publishing or deployment operation. Its frozen inputs consist of public source texts, 15 pairs of test queries, the [six editorial cases](GOSPEL_LENS_REVIEW.md#how-to-compare-models) and two Daily themes. Never substitute reader data. The same request builders, strict schema and response parsers serve the app and evaluation.

| Stage | Requests | Conservative reservation |
|---|---:|---:|
| `embed` | 60 corpus batches and one query batch to `openai/text-embedding-3-large`, 1,536 dimensions | $1.22 |
| `analyze` | Local L2 retrieval and UMAP only | $0 |
| `review` | Six Terra reflections and two Sol dailies, each in English and Swedish | $4.80 |
| `baseline` | Optional eight Grok 4.3 comparisons | $4.80 |

For the recovered run, [use the existing export](CURSOR_EVALUATION.md). One owner approval covering recovery and the unstarted comparison suffices. The `compare` stage runs only `review` and `baseline` for 16 writing requests and a $9.60 reservation. It verifies the same manifest before both stages and works independently of UMAP. Its summary excludes earlier spending.

For a new evaluation from scratch only, `full` requires separate owner approval. The full command uses the same key for all 77 requests. It reserves $10.82 across stages, verifies the fresh export before each use, performs the map and retrieval checks, and writes a mixed set of 16 bilingual cards and a cost report. This local evaluation leaves human review and independent provenance checks outstanding. No database or deployment consumes its outputs automatically.

Both `full` and `compare` accept a weekly key and allow the BYOK accounting toggle to be off. A reset cannot expand the fixed request plan. Individual stages retain their non-resetting key requirement with BYOK counted. The reservations cover 2 cents per embedding request and 60 cents per generation. Actual cost depends on usage. Run only on a trusted workstation with a dedicated evaluation key, verified routing and data-retention terms, and a new private absolute output directory outside Git. Keep bring-your-own-key routing off. Use the hidden `--prompt-key` input in a private terminal or inject `GOSPEL_EVAL_KEY` from a secret manager for that process only. Never put the key in chat, shell arguments, a repository file or the application's environment.

### Separate stage approvals

If the owner approves only individual stages, skip the full command and use `PYTHONPATH=apps/api python -m scripts.verify_models --snapshots "$SNAPSHOTS"` with the following arguments in order. Never enable the application worker or change a server environment for evaluation.

1. For the embedding export add `--stage embed --output "$BUNDLE"`. Only paid stages require both `--authorize-paid-evaluation` and `--max-cents "$APPROVED_CENTS"`. The [transport](../scripts/eval_provider.py) checks the key's limit and remaining balance at the fixed OpenRouter key endpoint before any billable request. Unknown accounting fields, a recurring or excessive cap, mismatched model, invalid schema, missing price or excess cost stop the run. There are no retries. A failed request may still cost money. Reconcile the private usage log with the provider before any further attempt.
2. Independently review the model, routing, usage and origin of the complete export. Record the approved SHA-256 of `manifest.json` outside the bundle. A checksum alone cannot establish provenance. Keep the approved bundle and hash fixed for the next stages.
3. With the key removed, add `--stage analyze --bundle "$BUNDLE" --manifest-sha256 "$APPROVED_HASH" --output "$MAP_REVIEW"`. This checks source UUIDs and input hashes, verifies the usage log and query vectors, produces rankings and fits UMAP from those same vectors. Inspect the map, both languages' candidate pools and missed cases. A finite projection alone does not demonstrate useful neighborhoods. The [candidate builder](CANDIDATE.md#builder-contract) expects `vectors.jsonl` and its own file digest, distinct from the manifest digest. Database verification remains separate.
4. Only after retrieval review and separate spending approval, use the same bundle arguments with `--stage review` and a fresh output folder, plus the two paid flags. A separately approved `--stage baseline` uses identical cases. The program validates selected IDs and both editions, records token usage, reported cost and latency, and flags issues for human review. No reading is published.
5. Check the manifest hashes of `cards.json` and `private-key.json`. The latter maps random review tokens to model names and comparison hashes. Match comparison hashes per case across runs to verify identical prompts, candidates and response schemas. Keep that mapping away from reviewers. Mix cards across runs and randomize order before sharing privately with authorized reviewers. Treat generated strings as untrusted text. Have English and Swedish readers score the five criteria, compare meaning and reject invented scripture, divine certainty or pressure to resume unsafe contact. Keep scores and all raw artifacts outside Git.

## Existing installation

Follow the [release checklist](DEPLOYMENT.md#future-release-checklist) under separate authorization. Establish capacity and stop thresholds from existing monitoring. Never run this rehearsal or drive test traffic against the shared host. Preserve the original project, archive and volume. Verification does not grant permission to merge or switch.
