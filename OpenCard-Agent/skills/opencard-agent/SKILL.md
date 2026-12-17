---
name: opencard-agent
description: Generate, build, review and revise static OpenHarmony ArkTS service cards using the OpenCard Agent repository workflow. Use for a fixed three-size reproduction, an authorized natural-language card task, continuing an existing work as a new version, attaching review feedback, or inspecting/exporting its registered evidence.
---

# OpenCard Agent

Use the repository's existing CLI and contracts. This Skill guides a coding host; the executable workflow lives in the repository. Do not replace task registration, capability checks or real compilation with a prompt-only result.

## Locate the repository and choose the requested route

Find the OpenCard-Agent project root from the current workspace or the user's supplied path. It must contain `backend/pyproject.toml`, `examples/baseline-card`, `schemas/v0.1` and `workflows/card-generation/example`. Set a task-local `OPENCARD_PROJECT_ROOT` to that root, and run Python commands with `backend` as their working directory. Never assume the Skill is installed inside the repository or infer the project from a previous machine's absolute paths. If several checkouts are plausible, resolve which one is intended before writing.

Read the project's `AGENTS.md` and the latest paragraph of `docs/PROGRESS.md`. The supported implementation is OpenHarmony API20, static Column/Text with fixed data and 2×2/2×4/4×4 variants under explicit verified capability and display constraints. Capability support does not certify visual adaptation, commercial HarmonyOS or a device host.

Choose the route that matches the user's request:

- **Generate from external business data:** read [the external-data procedure](references/execution.md#external-business-data). Prepare a synthetic or redacted snapshot and use the JSON submission route.
- **Reproduce/test the pipeline:** use the fixed-response route below. Select a bundled example for the demo.
- **Generate the user's card from natural language:** read [execution.md](references/execution.md). Preserve their description, data, sizes and supported scope. Do not silently substitute the fixed-response example.
- **Continue an existing work:** read [execution.md](references/execution.md#continue-an-existing-work). `modify` creates a new version; the parent work is never rewritten.
- **Report a problem with a delivered card:** read [execution.md](references/execution.md#feedback-on-a-work). Feedback is anchored evidence, not a verdict.
- **Inspect/export an existing task or verify a bundle:** read the corresponding part of [execution.md](references/execution.md). Inspection does not need a new model request or a new SDK build. Bundle integrity verification does not require the original task store or SDK.

For unavailable features such as live API data, interaction widgets or unknown platform targets, explain the current limit and resolve the scope rather than generating a misleading static substitute.

## Fixed-response reproduction

Require Python 3.11/3.12, uv and the repository's locked dependencies. Use already supplied SDK/IDE paths; do not install or switch SDKs to make a probe pass. If dependencies need preparation, use the repository's `uv sync --locked --group dev` in its local environment, subject to the user's environment constraints.

Select a new output directory with an existing parent, separate from the baseline and Skill inputs. From `backend`, invoke:

```sh
uv run --locked python -m opencard.workflows.reproduce \
  --project-root "$OPENCARD_PROJECT_ROOT" \
  --output "$OPENCARD_NEW_OUTPUT" \
  --deveco-contents "$OPENCARD_DEVECO_CONTENTS" \
  --sdk-root "$OPENCARD_SDK_ROOT"
```

Set these task-local path variables from the user's actual checkout, chosen output and installed toolchain before running. The command performs doctor → two fixed responses → persistent task → real SDK build → accepted evidence bundle. No model key is required. Responses are `execution_kind=test`; their two budget reservations are not paid API calls. The build must still satisfy the real `tool` gate.

Use `--example reading` to demonstrate three-size reading progress or `--example course` to demonstrate three-size assignment and deadline layout. Use `--example meeting` to demonstrate three-size meeting time and location. The available examples also include `travel` and the default `study`. Use a new output directory for each run.

On success, inspect `result.json` and `final-task.json`; verify `evidence.zip` using:

```sh
uv run --locked python -m opencard.orchestration.bundle_cli "$OPENCARD_NEW_OUTPUT/evidence.zip"
```

An absent toolchain returns BLOCKED without creating the output. Failures/waits keep diagnostic files and do not export a success bundle. Do not overwrite the directory or rerun indefinitely; investigate the recorded error before proposing a fresh run. New requests have new identities and hashes; historical hash equality is not a reproduction requirement.

## Continue an existing work (new version)

Use this when the user wants to change an already delivered card. Reuse the same `task()` wrapper and task root; only the user's new wording belongs in the command:

```sh
task modify "$OPENCARD_PARENT_REQUEST_ID" \
  --description "$OPENCARD_REVISED_DESCRIPTION" \
  --idempotency-key "$OPENCARD_IDEMPOTENCY_KEY" \
  --max-calls "$OPENCARD_MAX_CALLS" --max-active-seconds 360
task advance "$OPENCARD_CHILD_REQUEST_ID"
task lineage "$OPENCARD_CHILD_REQUEST_ID"
task compare "$OPENCARD_PARENT_REQUEST_ID" "$OPENCARD_CHILD_REQUEST_ID"
```

Rules the CLI enforces; do not work around them:

- The parent must be a terminal, uncancelled request that owns accepted `card_spec`, `layout_spec` and `source_manifest` artifacts. In-progress work is not editable (`MODIFY_PARENT_NOT_EDITABLE`, `MODIFY_BASELINE_MISSING`).
- Sizes, display targets and delivery level are inherited from the parent command. A revision may re-word the need; it must not silently widen or narrow scope.
- `modify` only registers the new request. It never re-runs, refunds or resets the parent's model budget, and the parent's directory, registry and accepted payloads stay untouched.
- The child has its own budget ceiling and must be authorized like any other `advance`.
- Report the lineage (version numbers, `relation`, state) and the comparison by artifact kind. `compare` reads accepted payloads only and never re-renders; `truncated=true` means the diff list was capped.
- `VERSION_CHAIN_TOO_DEEP` and `VERSION_CHAIN_CYCLE` are distinct failures: do not retry a broken or cyclic chain, inspect the stored requests instead.

## Attach feedback to a work

Feedback records where a delivered card misbehaves. It is immutable evidence and never a delivery verdict:

```sh
task feedback-add "$OPENCARD_REQUEST_ID" --file "$OPENCARD_FEEDBACK_FILE"
task feedback-list "$OPENCARD_REQUEST_ID"
```

`$OPENCARD_FEEDBACK_FILE` holds a `FeedbackDraft`: `category` (`text_truncated`, `wrong_component`, `missing_required`, `layout_density`, `other`), `description`, optional `severity`, `expected`, `actual`, `reporter`, `size`, `viewport`, `informationIds`, `nodeIds` and `artifactRefs`.

Rules the CLI enforces:

- The request needs at least one accepted artifact (`FEEDBACK_WITHOUT_BASELINE`).
- For card feedback, pass the selected version's request ID and set `size`. The service records the accepted layout reference automatically. If `nodeIds` are supplied, each must exist in that layout variant.
- Each `artifactRef` must equal an accepted artifact of that same request; a fabricated hash, another work's artifact or the previous version's artifact is rejected (`FEEDBACK_UNKNOWN_ANCHOR`).
- The same draft submitted twice is idempotent; concurrent writers are serialized per request (`FEEDBACK_BUSY` after a short wait means retry later, not that the record was lost).
- Feedback does not change task state, checks, error codes, HAP eligibility or preview conclusions. Never present a feedback record as a PASS/FAIL verdict, and never treat a delivered card's feedback count as adaptation evidence.

## Evidence and reporting

Keep four conclusions separate: source generation, real compilation, adaptation review and device runtime. A source_build COMPLETED task or integrity PASS cannot certify the last two. Report checks and every preview report with its original denominator, scope and missing cases; do not select only a later PASS and hide partial/failed reports.

The new fixed-response task has no preview evidence. Do not attach another request's screenshots or the historical six-view PASS. An actual preview association needs the exact input, production/preview source identities, frozen display targets, criteria and accepted observations; the CLI checks these relationships. Read [execution.md](references/execution.md) before collecting/linking evidence.

Preserve required text and size-dependent typography. Capacity WAITING_INPUT is not a reason to drop information, shrink below policy, expand budgets or retry silently. Keep the old failure; a revised request is distinct and needs its own execution decision.

Summarize the request ID, new output/bundle paths, command outcome, real compiler status, preview/report scope and remaining gaps. State whether model responses were local fixtures or real API calls. Never include keys in descriptions, commands, files or reports. Do not sign/install HAPs, connect or flash hardware as part of this Skill unless separately requested.
