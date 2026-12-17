# Natural-language tasks and evidence operations

Use only the section needed for the current request. Paths below are task-local variables, not presets; set them to absolute paths before changing working directory. The full repository is required for templates, locked dependencies and examples. Do not search for or read stored credentials without the user's authorization. When the user explicitly requests reuse of their saved configuration, load only the relevant credential into the task process environment; never print it or copy it into repository files, command text or logs.

## External business data

From the developer's supplied schema and display request, select only the values the card needs. Write a bounded JSON snapshot using the [external data protocol](../../../docs/developer-integration/DESIGN.md) and the examples in `backend/examples/developer-integration`. Use source field names and JSON Pointers for units, field semantics and required sizes. Set `dataPolicy` to `synthetic_or_redacted` only after checking the input. Remove credentials, personal data and private values before submission. The local CLI stores the submitted sample. Configured external model services receive sample data during advance.

Use the same `task()` wrapper below, with the verified display-target file matching the sizes declared in JSON:

```sh
task submit --data-file "$OPENCARD_DATA_FILE" \
  --display-targets "$OPENCARD_DISPLAY_TARGETS" \
  --idempotency-key "$OPENCARD_IDEMPOTENCY_KEY" --max-calls 2
task advance "$OPENCARD_REQUEST_ID"
task get "$OPENCARD_REQUEST_ID"
task export-bundle "$OPENCARD_REQUEST_ID" --output "$OPENCARD_BUNDLE"
```

Keep the returned request ID, check the actual build status and inspect registered artifacts. Follow the existing authorization, model budget and artifact delivery rules. The generated source represents a static snapshot for the developer's own integration.

For explicit developer-interface acceptance on the existing pinned Windows SDK, use the project-local `scripts/developer_preview.py` after a completed real build; see [acceptance instructions](../../../docs/developer-integration/ACCEPTANCE.md). It captures the frozen task targets in a hidden SDK renderer, registers source/input/image identities and exports render evidence with visual status NOT_RUN. It makes no model calls and does not integrate a host application. A visual verdict requires a separate, identified review of the actual images; assistant review must not be described as independent human approval.

## Natural-language generation

Capture the user's description/static data, size subset, real display targets and budget. Reuse verified target profiles from `backend/examples` only when the intended platform and viewports match. Unknown device specifications are unresolved targets, not dimensions to invent. Keep one production data case for the current task-preview association.

Use `backend/examples/profile-static-three-sizes.json` for the current limited static implementation. For all three sizes use `backend/examples/display-targets-three-sizes.json` (six Previewer targets); for only2×2 use `backend/examples/display-targets-2x2.json` and `--sizes 2x2`. Other subsets require a matching target file preserving each selected profile's provenance; declared request sizes and target sizes must match. These declarations do not themselves prove the card has been previewed.

From backend, check the actual toolchain before new generation:

```sh
uv run --locked python -m opencard.execution.doctor \
  --deveco-contents "$OPENCARD_DEVECO_CONTENTS" --sdk-root "$OPENCARD_SDK_ROOT"
```

Doctor PASS covers its implemented pinned metadata/runtime checks, not disk space, IDE UI, ohpm/hdc, all SDK binaries, credentials, network or rendering. Missing tools remain BLOCKED. Do not weaken the SDK/version checks or install a large toolchain as an implicit fallback.

For task operations, define this shell function in backend; it delegates to the existing CLI and adds no retry loop:

```sh
task() {
  uv run --locked python -m opencard.orchestration.cli \
    --root "$OPENCARD_TASK_ROOT" \
    --profile "$OPENCARD_PROJECT_ROOT/backend/examples/profile-static-three-sizes.json" \
    --template "$OPENCARD_PROJECT_ROOT/examples/baseline-card" \
    --template-manifest "$OPENCARD_PROJECT_ROOT/schemas/examples/v0.1/source-manifest.json" \
    --deveco-contents "$OPENCARD_DEVECO_CONTENTS" \
    --sdk-root "$OPENCARD_SDK_ROOT" "$@"
}
```

Submit using the user's actual description and chosen idempotency key, not a copied example's content. For the three-size route:

```sh
task submit --description "$OPENCARD_DESCRIPTION" \
  --idempotency-key "$OPENCARD_IDEMPOTENCY_KEY" \
  --sizes 2x2 2x4 4x4 \
  --display-targets "$OPENCARD_PROJECT_ROOT/backend/examples/display-targets-three-sizes.json" \
  --max-calls "$OPENCARD_MAX_CALLS" --max-active-seconds 360
```

Submit/get do not request the model. Save the returned requestId. The first execution with `task advance "$OPENCARD_REQUEST_ID"` is the paid boundary: use only the user's authorization and remaining budget for this run. Prior historical API calls or a configured key do not grant new spend. If that authorization is missing, prepare the request and explain that advance requires it; do not execute it. A current standing authorization from this user for this project and their credentials also counts; read the project AGENTS.md and do not ask again for each ordinary run within that scope. Standing authorization does not reset task budgets or authorize unlimited retries. Once this run is authorized, do not repeatedly ask the same permission.

Have the user configure `DEEPSEEK_API_KEY` in the execution process environment, rather than chatting or committing it. `doctor --require-model-key` optionally checks nonblank presence only, not validity or balance. Do not instantiate another provider client outside task.advance, reset the budget per size, or add supplier retries.

## Status, capacity and interruption

Use `task get "$OPENCARD_REQUEST_ID"` and, when useful, history/events. Interpret source_build COMPLETED separately from preview checks. The CLI returns FAILED=1, BLOCKED_ENVIRONMENT=2, WAITING_INPUT=3; other zero-exit states such as CANCELLED are not successful delivery.

- WAITING_INPUT: retain the capacity/structure diagnostics and required information. If the user wants revised wording, `retry-capacity` creates a separate request with inherited constraints and its own budget ceiling; it does not refund old usage or authorize new spend. No general clarification resume is implemented.
- BLOCKED/FAILED: inspect the fixed error code and retained logs. Correct the actual cause, rather than increasing retries/token budgets or changing supported targets.
- Cancel/interruption: use existing cancel/recover semantics. Recovery resolves interrupted claims; it is not permission to replay model work. Never delete the task DB to unlock or reset accounting.

## Continue an existing work

A revision is a new request, never an edit in place. Use it when the user wants the delivered card changed:

```sh
task modify "$OPENCARD_PARENT_REQUEST_ID" \
  --description "$OPENCARD_REVISED_DESCRIPTION" \
  --idempotency-key "$OPENCARD_IDEMPOTENCY_KEY" \
  --max-calls "$OPENCARD_MAX_CALLS" --max-active-seconds 360
```

`modify` returns a new `requestId` with `version = parent + 1` and `modifyOfRequestId` set. It registers only; execution still requires `task advance` and the same authorization test as any paid run. Confirm with the user before advancing if the budget was not already authorized.

Preconditions checked by the service: the parent is terminal and uncancelled (`COMPLETED` or `BLOCKED_ENVIRONMENT`), and it has accepted `card_spec`, `layout_spec` and `source_manifest`. Otherwise expect `MODIFY_PARENT_NOT_EDITABLE` or `MODIFY_BASELINE_MISSING`; do not fabricate artifacts or force a parent state to make it editable.

Inherited from the parent command, not from CLI flags: `sizes`, display targets and delivery level. A revision changes wording and its own budget only. The parent stays byte-identical: its directory, registry and accepted payloads are not rewritten, and its model budget is never refunded or reset.

Read the history with:

```sh
task lineage "$OPENCARD_CHILD_REQUEST_ID"
task compare "$OPENCARD_PARENT_REQUEST_ID" "$OPENCARD_CHILD_REQUEST_ID"
```

`lineage` walks `modify`/`retry` parents to the root and reports `version`, `relation` and state. `compare` reports each artifact kind as `same`, `changed`, `only_left` or `only_right`; for `card_spec`/`layout_spec` it adds bounded JSON-pointer differences over accepted payloads. It never re-runs generation, reads screenshots or upgrades a verdict. `VERSION_CHAIN_TOO_DEEP` and `VERSION_CHAIN_CYCLE` are distinct; both mean inspect stored requests rather than retrying.

## Feedback on a work

Feedback binds a reported defect to a delivered version. It is accepted evidence, not a verdict, and it never changes task state, checks, error codes, HAP eligibility or preview conclusions.

The draft file is a `FeedbackDraft`:

```json
{
  "category": "text_truncated",
  "description": "2x2 下书名被截断，作者消失",
  "expected": "书名与作者完整显示",
  "actual": "显示为「数据库系统概…」",
  "severity": "major",
  "reporter": "user",
  "size": "2x2",
  "informationIds": ["title_info"],
  "nodeIds": ["v2x2_title"]
}
```

Use the selected version's request ID and set `size` to bind feedback to its accepted layout. If you supply `nodeIds`, copy them from the selected variant. When size is omitted, all supplied nodes must belong to one variant and its size is recorded. Optional `artifactRefs` must match accepted references from that request. An explicit layout reference pins that accepted revision. `viewport` accepts `{width, height, unit: "vp"}`.

```sh
task feedback-add "$OPENCARD_REQUEST_ID" --file "$OPENCARD_FEEDBACK_FILE"
task feedback-list "$OPENCARD_REQUEST_ID"
```

To reopen the exact layout after a newer work version exists, read the feedback's `requestId`, `size` and `layout_spec` reference in `artifactRefs`. Run `task export <requestId> <artifactId> --revision <revision> --output <layout.json>`, then find the recorded size in `variants`.

Enforced behavior: at least one accepted artifact is required (`FEEDBACK_WITHOUT_BASELINE`); forged, cross-request or previous-version references are rejected (`FEEDBACK_UNKNOWN_ANCHOR`); the identical draft is idempotent; concurrent writers are serialized per request and can return `FEEDBACK_BUSY` (retry later, the record is not lost). Never anchor feedback to another work to bypass the check, and never describe feedback as a PASS/FAIL result or as adaptation evidence.

## Actual preview association

When requested, read the repository's `docs/development/manual-preview-registration-report.md` and `docs/development/task-preview-link-report.md` for the existing case/selection contract and capture procedure. They are in the located project root, not relative to the installed Skill. Use actual DevEco rendering tied to the task's input and controlled source snapshots. Never invent screenshots, observations, credentials of acceptance or PASS annotations.

After registering actual evidence, associate it and inspect all reports:

```sh
task attach-preview "$OPENCARD_REQUEST_ID" \
  --evidence-root "$OPENCARD_EVIDENCE_ROOT" --selection "$OPENCARD_SELECTION_FILE"
task preview-reports "$OPENCARD_REQUEST_ID"
```

Only completed tasks with explicit targets and one matching production data case are supported. Missing observations remain NOT_RUN over the full target plan; FAIL and test/synthetic BLOCKED are retained. The task's original preview/device checks are not automatically upgraded by an attachment. If the IDE/capture mechanism is unavailable, preserve that gap rather than silently reducing the matrix.

## Export and offline inspection

For a completed task, export all accepted artifact revisions and all report versions without overwriting a file:

```sh
task export-bundle "$OPENCARD_REQUEST_ID" --output "$OPENCARD_NEW_BUNDLE"
```

For an already supplied bundle, only this command is needed from the installed repository environment:

```sh
uv run --locked python -m opencard.orchestration.bundle_cli "$OPENCARD_EXISTING_BUNDLE"
```

Offline verification needs no original task store, SDK or model key. `integrity=PASS` means copied bytes and report consistency; it does not recompile, reassess images, verify a digital signature or recreate M03's authoritative receipts. `previewSummaries=[]` means no linked preview report. If a report is present, retain its data/target/source scope and denominator.

Report known limits using current project evidence. The prior18-case matrix has2×2 long-text failures; a normal-data pass does not resolve those or verify other fonts/themes, commercial HarmonyOS or hardware. The current real three-size model test status is recorded in the project's latest progress, not inferred from fixed-response reproduction.
