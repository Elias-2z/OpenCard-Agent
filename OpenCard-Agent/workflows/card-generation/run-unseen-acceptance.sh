#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 || ( $1 != submit && $1 != advance ) ]]; then
  printf '%s\n' 'Usage: bash workflows/card-generation/run-unseen-acceptance.sh submit|advance' >&2
  exit 2
fi

mode=$1
workflow=$(cd "$(dirname "$0")" && pwd)
cd "$workflow/../../backend"
run=../runs/unseen-acceptance-20261123
deveco=${OPENCARD_DEVECO_CONTENTS:-/Applications/DevEco-Studio.app/Contents}
sdk=${OPENCARD_SDK_ROOT:-$HOME/Library/OpenHarmony/Sdk}
task() {
  .venv/bin/python -m opencard.orchestration.cli \
    --root "$run/tasks" --profile examples/profile-static-three-sizes.json \
    --template ../examples/baseline-card \
    --template-manifest ../schemas/examples/v0.1/source-manifest.json \
    --deveco-contents "$deveco" --sdk-root "$sdk" "$@"
}

if [[ $mode == advance ]]; then
  .venv/bin/python -m opencard.execution.doctor \
    --deveco-contents "$deveco" --sdk-root "$sdk" --require-model-key
fi

plan="$workflow/unseen-acceptance.json"
cases=$(jq -er '.cases[].id' "$plan")
mkdir -p "$run"
while IFS= read -r case_id; do
  description=$(jq -er --arg id "$case_id" '.cases[] | select(.id == $id) | .description' "$plan")
  view=$(task submit --description "$description" --idempotency-key "unseen-first-$case_id" \
    --sizes 2x2 2x4 4x4 --display-targets examples/display-targets-three-sizes.json \
    --max-calls 2 --max-active-seconds 360)
  request=$(jq -er '.requestId' <<<"$view")
  if [[ $mode == advance && $(jq -er '.state' <<<"$view") == RECEIVED ]]; then
    if task advance "$request" > "$run/$case_id.advance.json"; then
      result=0
    else
      result=$?
    fi
    printf 'advance %s exit=%s\n' "$case_id" "$result" >&2
  fi
  view=$(task get "$request")
  printf '%s\n' "$view" > "$run/$case_id.json"
  jq -c --arg case "$case_id" '{case: $case, requestId, state, modelCallsReserved, checks}' <<<"$view"
done <<<"$cases"
