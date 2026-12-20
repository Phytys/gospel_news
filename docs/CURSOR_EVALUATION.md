# Cursor task — one capped bilingual model evaluation

Use this task **only when the owner explicitly requests one full run including Grok with an $11 total limit**. This document grants no spending permission on its own. It is separate from the [offline development task](CURSOR_PROMPT.md). A successful run authorizes neither a merge nor a release.

## Scope for Cursor

Use a clean checkout of the reviewed PR #1 head (`codex/gospel-lens-bilingual`) on a trusted Linux or WSL workstation. Keep the existing working tree and any local Compose overrides untouched. No Docker, GitHub Actions, database or production credentials are needed. Do not log into the shared VPS, read its environment, run UMAP there, change application settings, redeploy, merge, or push results. Never use live reader requests.

The single run covers all 4,684 source texts, 38 fixed queries, an offline map, six Terra reflections, two Sol dailies and eight matched Grok 4.3 comparisons. There are 77 planned inference requests. The $10.82 reservation is conservative. The **$11 ceiling applies once across the entire run**. All provider flags in the app stay off.

## Prepare without credentials

Bring the reviewed [publisher snapshots](CANDIDATE.md#inputs) to the workstation. If both files are already available, set `SNAPSHOTS` to their folder and omit the download command. Otherwise use this setup from the clean repository root. Start in a private Bash terminal with Python 3.12 and no inherited application or provider variables. Use an existing locked virtual environment if available. Keep all evaluation files outside any Git checkout.

```bash
set -euo pipefail
umask 077
WORK="$(mktemp -d "$HOME/gospel-eval.XXXXXXXX")"
python3.12 -m venv "$WORK/venv"
source "$WORK/venv/bin/activate"
python -m pip install --require-hashes --only-binary=:all: -r apps/api/requirements.txt
export PYTHONPATH=apps/api OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export SNAPSHOTS="$WORK/snapshots"
python scripts/prepare_snapshots.py --download --output "$SNAPSHOTS"
python -m unittest discover -s tests/unit -p 'test_model_run.py'
python -m scripts.verify_models --snapshots "$SNAPSHOTS" | diff -u docs/evidence/plan.json -
```

A different edition, incorrect plan or failed check stops the task. Retain the same shell and work directory. Check that the workstation can use direct HTTPS to `openrouter.ai` with normal TLS verification. The paid client ignores environment proxy overrides. Never disable TLS verification.

## Supply the key privately and run once

Use a dedicated [OpenRouter inference key](https://openrouter.ai/settings/keys) with an **$11 credit limit**, **no reset**, and **Include BYOK in limit** enabled. Use a workspace with no external provider keys configured. Keep the live site key and its settings unchanged. A shared, uncapped, automatic-reset or management key is unsuitable. If the only available key is the site's production key, leave it on the server and create a disposable test key instead.

The owner can type or paste the test key into the **hidden terminal prompt** on their own machine. Cursor should prepare the command and leave secret entry to the owner in a private, unrecorded terminal. Do not ask for it in chat, place it in a command, store it in a file, or read it back. A secret manager may instead inject `GOSPEL_EVAL_KEY` for the evaluation process only. In that case omit `--prompt-key`. Use just one method.

```bash
python -m scripts.verify_models --stage full --snapshots "$SNAPSHOTS" \
  --output "$WORK/results" --max-cents 1100 --authorize-paid-evaluation --prompt-key
```

The runner validates the [key budget](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-api-key) before each paid stage. The first check reserves the entire plan against the available balance. Each later check covers the remaining planned requests. An excessive or unknown cap, missing cost, reported BYOK route, unconfirmed model, invalid schema, failed source selection, changed export or failed projection stops the run. There is no automatic retry, fallback or database import.

**If interrupted or rejected, stop.** A failed request can still incur charges. Never start a second run or create a replacement budget to bypass a rejection. Reconcile OpenRouter activity and the private usage logs, and report only the failed stage, reason and known charges. Do not paste raw errors containing headers or provider bodies. Revoke the temporary key after the evaluation or on failure.

## Review and report

1. Confirm `$WORK/results/summary.json` exists. Check the total reported cost against provider activity, the 77 requests, per-model usage and elapsed times, 4,684 map points and 114 Thomas points. Check the retrieval ranks and candidate lists in `analyze/retrieval.json`, including grief, rent, unsafe contact, doubt, recognition and time with loved ones. Inspect the map. A reference outside the shortlist is a reason to examine alternatives.
2. Review the 16 randomly mixed bilingual answers in `blind-cards.json` before reading the private model mappings. Each card includes the synthetic scenario, selected texts, automated flags and a rubric. Score English and Swedish separately. Look for an accurate link to a specific detail, natural language, respect for grief and safety, and one practical optional step. Reject invented scripture, divine certainty and pressure to reconnect. Distinguish automated judgments from actual reader feedback.
3. Match tokens against the two private mapping files only after scoring. Compare Terra with Grok on the six reflections and Sol with Grok on the two dailies. Report strengths, problems, costs and a model recommendation. If a human review is still needed, say so. Keep all raw outputs private and untracked. No test result changes the release hold.

To reproduce the **simulation only** with zero paid calls, use the same setup without any keys and run `PYTHONPATH=apps/api:tests/unit python -m unittest discover -s tests/evaluation -v`. The test uses synthetic 1,536-dimensional lexical vectors, real UMAP and mock bilingual replies. It discards its temporary files. This exercise cannot validate provider quality or prices.
