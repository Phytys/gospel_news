# Cursor task — finish the bilingual writing comparison

**The map is recovered. Skip straight to `compare`.** One owner instruction covering both recovery and the 16 writing requests is sufficient. Offline work makes no provider calls and leaves the writing authorization unused. A task limited to offline work ends before spending. This file alone grants no permission to spend.

Use the clean evaluation code at `dc930bd` on the original workstation. Leave the live site, VPS, database and archive untouched. No merge or deployment. Do not run `evaluate.sh --approve-20`, `full`, `embed` or `analyze` again.

## Use the saved results

- Set `WORK` to the original private directory containing `results/embed`, `recovered-analysis` and `venv`. Keep the original `SNAPSHOTS` path if it was set. Use the same reviewed `APPROVED_HASH` as before. It is the SHA-256 of `results/embed/manifest.json`, recorded as `input_manifest_sha256` in `recovered-analysis/manifest.json`. The map digest is a different value.
- Check for previous writing activity. If `comparison/summary.json` already exists, review those results. If a comparison has started or billing is uncertain, preserve the files and reconcile usage. Never start a duplicate run or overwrite an output directory.
- Count all previous charges against the original $20 total. Check that the $9.60 reservation fits the remaining budget. Use only the temporary evaluation key. A weekly reset and the BYOK accounting toggle off are supported. Keep external provider routing off and credentials out of chat, files, shell arguments and logs.

## Run the 16 writing requests once

In the same clean checkout with the same `WORK`, `SNAPSHOTS` and `APPROVED_HASH`, use a private terminal for hidden key entry. For a secret manager injecting `GOSPEL_EVAL_KEY` into that process only, omit `--prompt-key`.

```bash
PYTHONPATH=apps/api PYTHONNOUSERSITE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  "${WORK:?}/venv/bin/python" -u -m scripts.verify_models --stage compare \
  --snapshots "${SNAPSHOTS:-$WORK/snapshots}" --bundle "$WORK/results/embed" \
  --manifest-sha256 "${APPROVED_HASH:?}" --output "$WORK/comparison" \
  --max-cents 2000 --authorize-paid-evaluation --prompt-key
```

The [runner](../scripts/verify_models.py) checks the export and available credit before each paid stage. Any failure ends the attempt. Never automatically retry. Reconcile the private usage logs with OpenRouter even after a failure. Report both the writing cost from `comparison/summary.json` and the cumulative cost including earlier attempts. Revoke the temporary key after the authorized attempt.

Review the 16 mixed answers in `comparison/blind-cards.json` before opening either private model mapping. Score English and Swedish separately. Look for natural language, an accurate connection to a passage, respect for grief and safety, and one practical optional step. Reject invented scripture, divine certainty and pressure to reconnect. Then match the review tokens to compare Terra with Grok 4.3 on six reflections and Sol with Grok 4.3 on two dailies. Report strengths, problems, costs and the simplest model choice that works in both languages. Distinguish automated judgments from reader feedback. Keep all raw outputs private and untracked.
