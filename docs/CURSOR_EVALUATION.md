# Cursor task — one $20 maximum evaluation including Grok

Use only with owner approval for one comparison. This document grants no spending or release permission. From the clean PR #1 branch (`codex/gospel-lens-bilingual`) on a trusted Linux or WSL workstation with Python 3.12 and venv, run once in a private terminal.

```bash
bash scripts/evaluate.sh --approve-20
```

**Use the temporary $20 inference key as configured.** A weekly reset and “Include BYOK in limit” off are supported. Enter the key at the hidden prompt or let the workstation’s secret manager inject `GOSPEL_EVAL_KEY` for this process. Use a workspace with no external provider keys configured. Keep the key out of chat, files, shell arguments and logs. Leave the live key, VPS, database and app settings untouched. No Docker or deployment is involved.

The [script](../scripts/evaluate.sh) creates a private work directory, installs locked dependencies, downloads and verifies [both editions](CANDIDATE.md#inputs), runs billing tests and checks the exact plan before inference. If verified files are already available, set `SNAPSHOTS` to that directory. Omitting `--approve-20` only prepares and checks the plan.

**The fixed plan reserves $10.82.** It covers 4,684 texts, 38 queries, an offline map, six Terra reflections, two Sol dailies and eight matched Grok 4.3 comparisons. A reset never adds requests to the 77 planned. The [key check](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-api-key) verifies available credit before each paid stage. The BYOK switch controls accounting. The runner stops on reported BYOK billing, invalid costs, mismatched model, an invalid answer or a failed source check. A rejected or interrupted request may still cost money. Never automatically retry or start a second run. Reconcile private usage logs with OpenRouter and revoke the temporary key after the attempt.

If a model check stops the run, review `model_check` and any `reported_model` in the private stage usage log. Share only the reason and a safe model identifier. Do not retry without fresh approval. The first attempt on `776f504` already consumed its authorization.

## Review and report

1. Open `results/summary.json` under the printed private work directory. Check the total reported cost against provider activity, the 77 requests, per-model usage and elapsed times, 4,684 map points and 114 Thomas points. Check the retrieval ranks and candidate lists in `analyze/retrieval.json`, including grief, rent, unsafe contact, doubt, recognition and time with loved ones. Inspect the map. A reference outside the shortlist is a reason to examine alternatives.
2. Review the 16 randomly mixed bilingual answers in `blind-cards.json` before reading the private model mappings. Each card includes the synthetic scenario, selected texts, automated flags and a rubric. Score English and Swedish separately. Look for an accurate link to a specific detail, natural language, respect for grief and safety, and one practical optional step. Reject invented scripture, divine certainty and pressure to reconnect. Distinguish automated judgments from actual reader feedback.
3. Match tokens against the two private mapping files only after scoring. Compare Terra with Grok on the six reflections and Sol with Grok on the two dailies. Report strengths, problems, costs and a model recommendation. If a human review is still needed, say so. Keep all raw outputs private and untracked. No test result changes the release hold.
