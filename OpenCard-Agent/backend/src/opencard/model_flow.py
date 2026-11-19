"""Two model roles -> checked specs -> deterministic generation -> optional build.

This linear composition is not the full resumable M07 orchestration service.
"""

import argparse
import asyncio
import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from opencard.agents import AgentRunner, CallBudget, DeepSeekClient
from opencard.agents.diagnostics import AgentOutputError
from opencard.agents.types import ModelClient, ModelResponse
from opencard.contracts import CardSpec, LayoutSpec, parse_contract, serialize_contract
from opencard.contracts.artifacts import CapabilityProfile
from opencard.contracts.base import ArtifactKind, ArtifactRef, Contract, Size
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import PortError, RunContext, ToolchainConfig
from opencard.contracts.io import parse_json
from opencard.contracts.messages import Question
from opencard.contracts.ports import CancellationToken
from opencard.execution import HvigorBuildRunner
from opencard.generation import generate_project, validate_static_card, verify_snapshot
from opencard.generation.presentation import Presentation, select_presentation
from opencard.generation.text_repair import propose_text_repair
from opencard.generation.typography import type_context
from opencard.validation.display_targets import require_model_scope
from opencard.validation.layout_identity import LayoutIdentityError


class ModelSummary(Contract):
    role: str
    model: str
    execution_kind: Literal["tool", "test"]
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    attempts: int


class FlowResult(Contract):
    status: Literal["GENERATED", "PASS", "FAIL", "BLOCKED", "WAITING_INPUT"]
    build_status: Literal["PASS", "FAIL", "BLOCKED", "NOT_RUN"] = "NOT_RUN"
    preview_status: Literal["NOT_RUN"] = "NOT_RUN"
    questions: list[Question] = []
    model_calls: list[ModelSummary] = []
    error_code: str | None = None
    source: Path | None = None


def _ref(
    kind: Literal["card_spec", "capability_profile"], artifact_id: str, path: Path, revision: int
) -> ArtifactRef:
    return ArtifactRef(
        artifact_id=artifact_id,
        kind=kind,
        revision=revision,
        path=path.name,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        schema_version="0.1.0",
    )


def _summary(role: str, response: ModelResponse) -> ModelSummary:
    return ModelSummary(
        role=role,
        model=response.model,
        execution_kind=response.execution_kind,
        prompt_tokens=response.prompt_tokens,
        completion_tokens=response.completion_tokens,
        total_tokens=response.total_tokens,
        attempts=response.attempts,
    )


async def run_model_flow(
    description: str,
    profile_path: Path,
    template: Path,
    template_manifest: Path,
    output: Path,
    client: ModelClient,
    config: ToolchainConfig | None = None,
    *,
    cancellation: CancellationToken | None = None,
    display_targets: DisplayTargets | None = None,
    requested_sizes: tuple[Size, ...] = ("2x2",),
    on_stage: Callable[[str], None] | None = None,
    on_artifact: Callable[[ArtifactKind, bytes], ArtifactRef] | None = None,
) -> FlowResult:
    if not description.strip() or len(description) > 8000:
        raise PortError("INVALID_DESCRIPTION", "Description must contain 1..8000 characters")
    if output.exists() or output.is_symlink():
        raise PortError("OUTPUT_EXISTS", "Output must be new")
    root, base = output.resolve(), template.resolve()
    if root.is_relative_to(base) or base.is_relative_to(root):
        raise PortError("UNSAFE_PATH", "Output must be separate from template")
    profile = parse_contract("capability-profile", profile_path.read_bytes())
    assert isinstance(profile, CapabilityProfile)
    require_model_scope(requested_sizes, display_targets, profile)
    root.mkdir(parents=True)
    (root / "profile.json").write_bytes(serialize_contract(profile))
    user_input: dict[str, object] = {"description": description, "sizes": list(requested_sizes)}
    if display_targets is not None:
        user_input["displayTargets"] = display_targets.model_dump(mode="json", by_alias=True)
    (root / "user-input.json").write_text(json.dumps(user_input, ensure_ascii=False) + "\n")
    profile_ref = _ref(
        "capability_profile", profile.profile_id, root / "profile.json", profile.revision
    )
    calls: list[ModelSummary] = []
    card_id = "card_" + hashlib.sha256(str(root).encode()).hexdigest()[:16]
    runner = AgentRunner()
    result = FlowResult(status="FAIL")

    def stage(name: str) -> None:
        if cancellation and cancellation.is_cancelled():
            raise PortError("CANCELLED", "Task cancellation requested")
        if on_stage:
            on_stage(name)

    try:
        stage("requirements")
        if on_artifact:
            profile_ref = on_artifact("capability_profile", (root / "profile.json").read_bytes())
            on_artifact("user_input", (root / "user-input.json").read_bytes())
        requirements = await runner.invoke(
            "requirements",
            client,
            description=description,
            card_id=card_id,
            revision=1,
            profile_ref=profile_ref,
            profile=profile,
            display_targets=display_targets,
            requested_sizes=requested_sizes,
            cancellation=cancellation,
        )
        calls.append(_summary("requirements", requirements.response))
        if requirements.questions:
            result = FlowResult(status="WAITING_INPUT", questions=list(requirements.questions))
        else:
            card = requirements.candidate
            assert isinstance(card, CardSpec)
            validate_static_card(card)
            if card.data.source.mode not in profile.data_modes:
                raise PortError("UNSUPPORTED_CAPABILITY", "Data mode not allowed by profile")
            card_path = root / "card-spec.json"
            card_path.write_bytes(serialize_contract(card))
            card_ref = (
                on_artifact("card_spec", card_path.read_bytes())
                if on_artifact
                else _ref("card_spec", card.card_id, card_path, card.revision)
            )
            stage("layout")
            layout_outcome = await runner.invoke(
                "layout",
                client,
                description=description,
                card_id=card.card_id,
                revision=1,
                profile_ref=profile_ref,
                profile=profile,
                card=card,
                card_ref=card_ref,
                display_targets=display_targets,
                requested_sizes=requested_sizes,
                cancellation=cancellation,
            )
            calls.append(_summary("layout", layout_outcome.response))
            if layout_outcome.questions:
                result = FlowResult(
                    status="WAITING_INPUT", questions=list(layout_outcome.questions)
                )
            else:
                layout = layout_outcome.candidate
                assert isinstance(layout, LayoutSpec)
                presentation = Presentation(layout)
                capacity_questions: list[Question] = []
                capacity_code = "TEXT_LAYOUT_NEEDS_CLARIFICATION"
                if display_targets is not None:
                    (root / "layout-agent-candidate.json").write_bytes(serialize_contract(layout))
                    try:
                        proposal = propose_text_repair(card, layout, display_targets)
                    except ValueError as exc:
                        raise PortError(
                            "INVALID_LAYOUT", "Inconsistent layout capacity inputs"
                        ) from exc
                    if not proposal.issues:
                        presentation = select_presentation(
                            card, proposal.layout, display_targets, description
                        )
                    accepted = proposal.layout if proposal.issues else presentation.layout
                    log = {
                        "kind": "text_capacity_estimate",
                        "method": "bounded_character_width_estimate",
                        "visualVerified": False,
                        "typography": type_context(
                            requested_sizes,
                            compact_focus_sizes=presentation.modes,
                            paired_reading=presentation.paired_reading,
                        ),
                        "inputLayoutSha256": hashlib.sha256(serialize_contract(layout)).hexdigest(),
                        "proposedLayoutSha256": hashlib.sha256(
                            serialize_contract(accepted)
                        ).hexdigest(),
                        "status": "NEEDS_INPUT" if proposal.issues else "WITHIN_ESTIMATE",
                        "changedSizes": [
                            before.size
                            for before, after in zip(
                                layout.variants, accepted.variants, strict=True
                            )
                            if before != after
                        ],
                        "presentation": presentation.modes,
                        "readingProgressField": presentation.reading_progress_field,
                        "readingProgressSizes": presentation.reading_progress_sizes,
                        "issues": [issue.model_dump(by_alias=True) for issue in proposal.issues],
                    }
                    log_bytes = (json.dumps(log, ensure_ascii=False, indent=2) + "\n").encode()
                    (root / "text-capacity.json").write_bytes(log_bytes)
                    if on_artifact:
                        on_artifact("raw_log", log_bytes)
                    if proposal.issues:
                        unsupported = any(
                            i.code == "TEXT_REPAIR_UNSUPPORTED" for i in proposal.issues
                        )
                        if unsupported:
                            capacity_code = "TEXT_LAYOUT_REVIEW_REQUIRED"
                        capacity_questions = [
                            Question(
                                question_id="text_capacity",
                                reason=(
                                    "当前布局尚无可靠的容量估计规则，需要人工核验。"
                                    if unsupported
                                    else " ".join(issue.message for issue in proposal.issues)
                                ),
                                question=(
                                    "请简化卡片内容或先完成预览确认；当前任务不会自动生成未经容量核验的布局。"
                                    if unsupported
                                    else "请用保留关键信息的简短文字提交新任务；当前任务停止生成。"
                                ),
                                blocking=True,
                                choices=[],
                            )
                        ]
                    else:
                        layout = accepted
                else:
                    presentation = select_presentation(card, layout, None, description)
                    layout = presentation.layout
                    if presentation.modes:
                        log_bytes = (
                            json.dumps(
                                {
                                    "kind": "presentation_selection",
                                    "targetVp": [132, 132],
                                    "presentation": presentation.modes,
                                    "readingProgressField": presentation.reading_progress_field,
                                    "typography": type_context(
                                        requested_sizes, compact_focus_sizes=presentation.modes
                                    ),
                                    "visualVerified": False,
                                },
                                indent=2,
                            )
                            + "\n"
                        ).encode()
                        (root / "presentation.json").write_bytes(log_bytes)
                        if on_artifact:
                            on_artifact("raw_log", log_bytes)
                if capacity_questions:
                    result = FlowResult(
                        status="WAITING_INPUT",
                        questions=capacity_questions,
                        error_code=capacity_code,
                    )
                else:
                    layout_path = root / "layout-spec.json"
                    layout_path.write_bytes(serialize_contract(layout))
                    stage("codegen")
                    snapshot = generate_project(
                        card_path,
                        layout_path,
                        template,
                        template_manifest,
                        root / "source",
                        compact_focus_sizes=presentation.modes,
                        two_zone="2x4" in presentation.modes,
                        reading_progress_field=presentation.reading_progress_field,
                        reading_progress_sizes=presentation.reading_progress_sizes,
                        grouped_reading="4x4" in presentation.modes,
                        paired_reading=presentation.paired_reading,
                    )
                    (root / "source-manifest.json").write_bytes(
                        serialize_contract(snapshot.manifest)
                    )
                    if on_artifact:
                        # generate_project has now checked semantic bindings too.
                        on_artifact("layout_spec", layout_path.read_bytes())
                        on_artifact("source_manifest", serialize_contract(snapshot.manifest))
                    result = FlowResult(status="GENERATED", source=snapshot.path)
                    if config is not None:
                        stage("validation")
                        build = await HvigorBuildRunner(verify_snapshot).build(
                            snapshot,
                            config,
                            RunContext("model_generated_build", root / "build", cancellation),
                        )
                        result = FlowResult(
                            status="BLOCKED" if build.status == "NOT_RUN" else build.status,
                            build_status=build.status,
                            source=snapshot.path,
                        )
    except AgentOutputError as exc:
        # HTTP has already completed, even though its candidate was rejected.
        calls.append(_summary(exc.role, exc.response))
        diagnostics = (
            json.dumps(
                {
                    "kind": "agent_output_diagnostics",
                    "role": exc.role,
                    "stage": exc.stage,
                    "issues": [issue.as_dict() for issue in exc.diagnostics],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        ).encode()
        (root / "agent-output-diagnostics.json").write_bytes(diagnostics)
        if on_artifact:
            on_artifact("raw_log", diagnostics)
        result = FlowResult(status="FAIL", error_code=exc.code)
    except LayoutIdentityError as exc:
        diagnostics = (
            json.dumps(
                {
                    "kind": "layout_identity_diagnostics",
                    "issues": [issue.model_dump(by_alias=True) for issue in exc.issues],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        ).encode()
        (root / "layout-id-diagnostics.json").write_bytes(diagnostics)
        if on_artifact:
            on_artifact("raw_log", diagnostics)
        result = FlowResult(status="FAIL", error_code=exc.code)
    except PortError as exc:
        blocked = exc.code in {
            "MODEL_AUTH_FAILED",
            "MODEL_BALANCE_INSUFFICIENT",
            "MODEL_RATE_LIMIT",
            "MODEL_SERVER_ERROR",
            "MODEL_OVERLOADED",
            "MODEL_HTTP_ERROR",
            "MODEL_TRANSPORT_ERROR",
            "MODEL_TIMEOUT",
            "MODEL_BUDGET_EXHAUSTED",
            "MISSING_API_KEY",
            "CANCELLED",
        }
        result = FlowResult(status="BLOCKED" if blocked else "FAIL", error_code=exc.code)
    result.model_calls = calls
    (root / "model-flow-report.json").write_text(result.model_dump_json(indent=2) + "\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="DeepSeek requirements/layout -> OpenHarmony card")
    parser.add_argument("--description", required=True)
    for name in ("profile", "template", "template-manifest", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--model", default=None)
    parser.add_argument("--sizes", nargs="+", choices=("2x2", "2x4", "4x4"), default=["2x2"])
    parser.add_argument("--display-targets", type=Path)
    parser.add_argument("--max-calls", type=int, default=4)
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--deveco-contents", type=Path)
    parser.add_argument("--sdk-root", type=Path)
    args = parser.parse_args()
    if args.build and (args.deveco_contents is None or args.sdk_root is None):
        parser.error("--build requires --deveco-contents and --sdk-root")
    try:
        display_targets = None
        if args.display_targets is not None:
            with args.display_targets.open("rb") as stream:
                raw = stream.read(2 * 1024 * 1024 + 1)
            parse_json(raw)
            display_targets = DisplayTargets.model_validate_json(raw)
        client = DeepSeekClient.from_env(model=args.model, budget=CallBudget(args.max_calls))
        config = ToolchainConfig(args.deveco_contents, args.sdk_root) if args.build else None
        result = asyncio.run(
            run_model_flow(
                args.description,
                args.profile,
                args.template,
                args.template_manifest,
                args.output,
                client,
                config,
                requested_sizes=tuple(args.sizes),
                display_targets=display_targets,
            )
        )
        (args.output / "model-attempts.json").write_text(
            json.dumps(
                [a.model_dump() for a in client.budget.attempts], ensure_ascii=False, indent=2
            )
            + "\n"
        )
    except (PortError, ValueError, OSError) as exc:
        print(
            json.dumps(
                {"status": "BLOCKED", "code": getattr(exc, "code", "MODEL_SETUP_ERROR")},
                ensure_ascii=False,
            )
        )
        return 2
    print(result.model_dump_json(indent=2))
    return {"GENERATED": 0, "PASS": 0, "FAIL": 1, "BLOCKED": 2, "WAITING_INPUT": 3}[result.status]


if __name__ == "__main__":
    raise SystemExit(main())
