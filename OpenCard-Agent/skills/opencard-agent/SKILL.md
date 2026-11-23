---
name: opencard-agent
description: Generate, build, and review static OpenHarmony ArkTS service cards using the OpenCard Agent repository workflow. Use for a fixed three-size reproduction, an authorized natural-language card task, or inspecting/exporting its registered evidence.
---

# OpenCard Agent

Use the repository's existing CLI and contracts. This Skill guides a coding host; the executable workflow lives in the repository. Do not replace task registration, capability checks or real compilation with a prompt-only result.

## Locate the repository and choose the requested route

Find the OpenCard-Agent project root from the current workspace or the user's supplied path. It must contain `backend/pyproject.toml`, `examples/baseline-card`, `schemas/v0.1` and `workflows/card-generation/example`. Set a task-local `OPENCARD_PROJECT_ROOT` to that root, and run Python commands with `backend` as their working directory. Never assume the Skill is installed inside the repository or infer the project from a previous machine's absolute paths. If several checkouts are plausible, resolve which one is intended before writing.

Read the project's `AGENTS.md` and the latest paragraph of `docs/PROGRESS.md`. The supported implementation is OpenHarmony API20, static Column/Text with fixed data and 2×2/2×4/4×4 variants under explicit verified capability and display constraints. Capability support does not certify visual adaptation, commercial HarmonyOS or a device host.

Choose the route that matches the user's request:

- **Reproduce/test the pipeline:** use the fixed-response route below. Select a bundled example for the demo.
- **Generate the user's card from natural language:** read [execution.md](references/execution.md). Preserve their description, data, sizes and supported scope. Do not silently substitute the fixed-response example.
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

## Evidence and reporting

Keep four conclusions separate: source generation, real compilation, adaptation review and device runtime. A source_build COMPLETED task or integrity PASS cannot certify the last two. Report checks and every preview report with its original denominator, scope and missing cases; do not select only a later PASS and hide partial/failed reports.

The new fixed-response task has no preview evidence. Do not attach another request's screenshots or the historical six-view PASS. An actual preview association needs the exact input, production/preview source identities, frozen display targets, criteria and accepted observations; the CLI checks these relationships. Read [execution.md](references/execution.md) before collecting/linking evidence.

Preserve required text and size-dependent typography. Capacity WAITING_INPUT is not a reason to drop information, shrink below policy, expand budgets or retry silently. Keep the old failure; a revised request is distinct and needs its own execution decision.

Summarize the request ID, new output/bundle paths, command outcome, real compiler status, preview/report scope and remaining gaps. State whether model responses were local fixtures or real API calls. Never include keys in descriptions, commands, files or reports. Do not sign/install HAPs, connect or flash hardware as part of this Skill unless separately requested.
