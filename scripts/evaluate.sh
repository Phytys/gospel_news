#!/usr/bin/env bash
# Off-host only. No argument prepares and verifies the plan without a key.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")/.."

if [[ $# != 0 && ( $# != 1 || ${1:-} != --approve-20 ) ]]; then
    echo 'Usage: bash scripts/evaluate.sh [--approve-20]' >&2
    exit 2
fi
if [[ -v OPENROUTER_API_KEY || -v API_OPENROUTER_API_KEY || -v WORKER_OPENROUTER_API_KEY ]]; then
    echo 'Use a clean shell without runtime keys.' >&2
    exit 1
fi
if [[ -v GOSPEL_EVAL_KEY ]]; then
    # Keep an injected credential out of install, download and test subprocesses.
    export -n GOSPEL_EVAL_KEY
elif (( $# )) && [[ ! -t 0 || ! -t 2 ]]; then
    echo 'Run in a private interactive terminal for hidden key entry.' >&2
    exit 1
fi

work="$(mktemp -d "$HOME/gospel-eval.XXXXXXXX")"
printf 'Private work directory: %s\n' "$work"
unset PYTHONHOME
export PYTHONNOUSERSITE=1 PYTHONPATH=apps/api OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=1
python3.12 -I -m venv "$work/venv"
python="$work/venv/bin/python"
"$python" -I -m pip install --quiet --disable-pip-version-check --require-hashes --only-binary=:all: -r apps/api/requirements.txt
if [[ -z ${SNAPSHOTS:-} ]]; then
    SNAPSHOTS="$work/snapshots"
    "$python" scripts/prepare_snapshots.py --download --output "$SNAPSHOTS"
fi
"$python" -m unittest discover -s tests/unit -p test_model_run.py
"$python" -m scripts.verify_models --snapshots "$SNAPSHOTS" | diff -u docs/evidence/plan.json -
echo 'Plan verified. 4,684 texts, 38 queries, 77 requests including Grok. $10.82 reserved, $20 maximum.'
if (( ! $# )); then
    echo 'Preparation only. No key read or inference requests made.'
    exit 0
fi

echo 'Use the temporary OpenRouter key in a workspace without external provider keys.'
key_args=(--prompt-key)
if [[ -v GOSPEL_EVAL_KEY ]]; then
    export GOSPEL_EVAL_KEY
    key_args=()
fi
"$python" -m scripts.verify_models --stage full --snapshots "$SNAPSHOTS" \
    --output "$work/results" --max-cents 2000 --authorize-paid-evaluation "${key_args[@]}"
printf 'Review %s/results/blind-cards.json before the model mapping. Revoke the temporary key.\n' "$work"
