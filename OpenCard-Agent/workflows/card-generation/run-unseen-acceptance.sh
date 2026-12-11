#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 || ( $1 != submit && $1 != advance && $1 != status ) ]]; then
  printf '%s\n' 'Usage: bash workflows/card-generation/run-unseen-acceptance.sh submit|advance|status' >&2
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

task_view() {
  local response returned_state result=0
  response=$(task "$@") || result=$?
  returned_state=$(jq -er 'select(.requestId | type == "string") | .state' <<<"$response") || {
    printf '%s\n' "$response" >&2
    return 1
  }
  case "$result:$returned_state" in
    0:*|1:FAILED|2:BLOCKED_ENVIRONMENT|3:WAITING_INPUT)
      printf '%s\n' "$response"
      ;;
    *)
      printf 'Unexpected task exit %s for %s\n' "$result" "$returned_state" >&2
      return 1
      ;;
  esac
}

if [[ $mode == advance ]]; then
  .venv/bin/python -m opencard.execution.doctor \
    --deveco-contents "$deveco" --sdk-root "$sdk" --require-model-key
fi

plan="$workflow/unseen-acceptance.json"
cases=$(jq -er '.cases[].id' "$plan")

if [[ $mode == status ]]; then
  while IFS= read -r case_id; do
    request=$(jq -er '.requestId' "$run/$case_id.json")
    view=$(task_view get "$request")
    previews='[]'
    if jq -e '.previewReports | length > 0' <<<"$view" >/dev/null; then
      previews=$(task preview-reports "$request" | jq -c '[.[].summary]')
    fi
    expectation=$(jq -c --arg id "$case_id" '.cases[] | select(.id == $id)' "$plan")
    jq -c --argjson expected "$expectation" --argjson previews "$previews" '{
      case: $expected.id,
      expectation: $expected.expectation,
      required: $expected.required,
      requestId, state, stage, errorCode, pendingQuestions, modelCallsReserved, checks,
      previewSummaries: $previews
    }' <<<"$view"
  done <<<"$cases"
  exit 0
fi

mkdir -p "$run"
while IFS= read -r case_id; do
  description=$(jq -er --arg id "$case_id" '.cases[] | select(.id == $id) | .description' "$plan")
  view=$(task_view submit --description "$description" --idempotency-key "unseen-first-$case_id" \
    --sizes 2x2 2x4 4x4 --display-targets examples/display-targets-three-sizes.json \
    --max-calls 2 --max-active-seconds 360)
  request=$(jq -er '.requestId' <<<"$view")
  if [[ $mode == advance && $(jq -er '.state' <<<"$view") == RECEIVED ]]; then
    advanced=$(task_view advance "$request")
    printf '%s\n' "$advanced" > "$run/$case_id.advance.json"
  fi
  view=$(task_view get "$request")
  printf '%s\n' "$view" > "$run/$case_id.json"
  jq -c --arg case "$case_id" '{case: $case, requestId, state, modelCallsReserved, checks}' <<<"$view"
done <<<"$cases"
