# Cursor task — recover the interrupted Gospel Lens evaluation

**Run offline analysis only. Stop before spending.** The operator reported that the `d1b77eb` run saved all 61 embedding responses and retrieval results. Both previous spending approvals have been used. Do not start `evaluate.sh --approve-20`, `full` or `embed` again. Keep the old results, the live site, the VPS and all databases untouched. No merge or deployment.

## Recover the map offline

Use a clean checkout of PR #1 on the original trusted workstation. Set `WORK` to the absolute private directory printed by the second run, normally `$HOME/gospel-eval.XXXXXXXX`. Use the original snapshots and locked virtual environment. If the run used an external `SNAPSHOTS` directory, set that path again. No downloads or key are needed.

Check the origin of `results/embed/manifest.json` against the original run and its private usage log. Expect 4,684 sources, 38 query vectors and 61 validated responses from `openai/text-embedding-3-large` at 1,536 dimensions. The provider can report `text-embedding-3-large`. Record the reviewed manifest digest from `sha256sum "$WORK/results/embed/manifest.json"` outside the bundle as `APPROVED_HASH`. Keep that value fixed. If the export is missing, incomplete or untrusted, stop and report what is missing.

Run from the repository root in a clean shell without app settings or a database URL. Allow the local UMAP compilation to finish. Keep the terminal open and capture the process exit code.

```bash
(
  set -eu
  umask 077
  unset GOSPEL_EVAL_KEY OPENROUTER_API_KEY API_OPENROUTER_API_KEY WORKER_OPENROUTER_API_KEY PYTHONHOME
  export PYTHONPATH=apps/api PYTHONNOUSERSITE=1 PYTHONFAULTHANDLER=1
  export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=1
  : "${WORK:?Set the original work directory}" "${APPROVED_HASH:?Set the reviewed manifest digest}"
  "$WORK/venv/bin/python" -u -m scripts.verify_models --stage analyze \
    --snapshots "${SNAPSHOTS:-$WORK/snapshots}" --bundle "$WORK/results/embed" \
    --manifest-sha256 "$APPROVED_HASH" --output "$WORK/recovered-analysis"
  cmp "$WORK/results/analyze/retrieval.json" "$WORK/recovered-analysis/retrieval.json"
)
```

Report whether retrieval matched, the English and Swedish scores for each group, and the map counts (expected 4,684 points including all 114 Thomas sayings). Inspect the nearest passages for the everyday situations. If the process stops, preserve the last progress line and exit code. The original log alone cannot establish the cause. The old `results/analyze/retrieval.json` can still be scored even if UMAP fails. Never overwrite an earlier folder or upload raw files.

**Stop here.** Return the findings without running the comparison.

## Only with fresh approval for 16 writing requests

This optional step reuses the same reviewed export. It has no map or embedding step. First reconcile prior charges with OpenRouter, check that no writing requests already ran, and confirm the remaining owner budget covers the $9.60 reservation. Count all attempts toward the original $20 total. Use only the temporary inference key in a workspace without external provider keys. A weekly reset and the BYOK accounting toggle off are supported. Keep credentials out of chat, files, shell arguments and logs.

In the same clean checkout with the same `WORK`, `SNAPSHOTS` and `APPROVED_HASH`, use a private terminal for hidden key entry. For a secret manager injecting `GOSPEL_EVAL_KEY` into that process only, omit `--prompt-key`.

```bash
PYTHONPATH=apps/api PYTHONNOUSERSITE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  "${WORK:?}/venv/bin/python" -u -m scripts.verify_models --stage compare \
  --snapshots "${SNAPSHOTS:-$WORK/snapshots}" --bundle "$WORK/results/embed" \
  --manifest-sha256 "${APPROVED_HASH:?}" --output "$WORK/comparison" \
  --max-cents 2000 --authorize-paid-evaluation --prompt-key
```

The [runner](../scripts/verify_models.py) checks the export and available credit before each paid stage. Any failure ends the attempt. Never automatically retry. Reconcile the private usage logs with OpenRouter even after a failure. The new `comparison/summary.json` covers only this comparison. Revoke the temporary key after the authorized attempt.

Review the 16 mixed answers in `comparison/blind-cards.json` before opening either private model mapping. Score English and Swedish separately. Look for natural language, an accurate connection to a passage, respect for grief and safety, and one practical optional step. Reject invented scripture, divine certainty and pressure to reconnect. Then match the review tokens to compare Terra with Grok 4.3 on six reflections and Sol with Grok 4.3 on two dailies. Report strengths, problems, costs and the simplest model choice that works in both languages. Distinguish automated judgments from reader feedback. Keep all raw outputs private and untracked.
