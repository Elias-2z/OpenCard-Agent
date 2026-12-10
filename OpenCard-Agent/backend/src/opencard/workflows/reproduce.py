"""Fixed offline responses -> persistent task -> real build -> evidence bundle.

No provider adapter, environment key, network transport, retries or preview reuse.
"""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from typing import Literal, get_args

from opencard.agents.roles import CandidatePayload
from opencard.contracts.base import Contract
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import PortError, ToolchainConfig
from opencard.contracts.io import parse_json
from opencard.contracts.model import AgentRole, ModelRequest, ModelResponse
from opencard.contracts.ports import CancellationToken
from opencard.contracts.tasks import SubmitCommand, TaskView
from opencard.execution.doctor import EnvironmentReport, inspect_environment
from opencard.orchestration import LocalTaskService
from opencard.orchestration.bundle import export_bundle

Example = Literal[
    "study",
    "travel",
    "reading",
    "course",
    "meeting",
    "pickup",
    "supply",
    "study-trend",
    "temperature-trend",
    "day-schedule",
    "class-schedule",
    "assignment-metric",
    "balance-metric",
    "course-entries",
    "pickup-entries",
    "defense-checklist",
    "study-comparison",
    "bill-comparison",
]


class ReproductionResult(Contract):
    kind: Literal["fixed_response_reproduction"] = "fixed_response_reproduction"
    workflow_version: Literal[1] = 1
    scope: Literal["offline_responses_source_build"] = "offline_responses_source_build"
    status: Literal["PASS", "FAIL", "BLOCKED", "WAITING_INPUT", "CANCELLED"]
    environment: EnvironmentReport
    task: TaskView | None = None
    fixture_calls: list[AgentRole]
    bundle_sha256: str | None = None


class _ReplayClient:
    model = "offline-workflow-fixture"

    def __init__(self, bodies: dict[AgentRole, str]) -> None:
        self.bodies = bodies
        self.calls: list[AgentRole] = []

    async def generate(
        self, request: ModelRequest, cancellation: CancellationToken | None = None
    ) -> ModelResponse:
        if cancellation is not None and cancellation.is_cancelled():
            raise PortError("CANCELLED", "Replay cancelled")
        expected = ("requirements", "layout")
        if len(self.calls) >= 2 or request.role != expected[len(self.calls)]:
            raise PortError("REPLAY_CALL_ORDER", "Fixed replay requires exactly two ordered roles")
        self.calls.append(request.role)
        return ModelResponse(
            content=self.bodies[request.role],
            model=self.model,
            finish_reason="stop",
            prompt_tokens=None,
            completion_tokens=None,
            total_tokens=None,
            attempts=1,
            duration_ms=0,
            execution_kind="test",
        )


def _read(path: Path) -> bytes:
    with path.open("rb") as stream:
        raw = stream.read(2 * 1024 * 1024 + 1)
    parse_json(raw)
    return raw


async def reproduce(
    root: Path, output: Path, config: ToolchainConfig, *, example: Example = "study"
) -> ReproductionResult:
    if example not in get_args(Example):
        raise PortError("UNKNOWN_REPRODUCTION_EXAMPLE", "Unknown fixed-response example")
    root, output = root.resolve(), output.absolute()
    if output.exists() or output.is_symlink():
        raise PortError("OUTPUT_EXISTS", "Reproduction output must be new")
    template = root / "examples/baseline-card"
    samples = root / "workflows/card-generation/example"
    if any(output.resolve().is_relative_to(p.resolve()) for p in (template, samples)):
        raise PortError("UNSAFE_PATH", "Output must be separate from workflow inputs")
    environment = inspect_environment(config)  # No model-key check and no task directory yet.
    if environment.status != "PASS":
        return ReproductionResult(status="BLOCKED", environment=environment, fixture_calls=[])
    hashes: dict[str, str] = {}
    if example != "study":
        samples = samples / example
        description_bytes = (samples / "description.txt").read_bytes()
        description = description_bytes.decode("utf-8").strip()
        hashes["description"] = hashlib.sha256(description_bytes).hexdigest()
    else:
        description = "本周学习：完成数据库实验，周五20:00截止；三规格保留任务和截止时间。"
    bodies: dict[AgentRole, str] = {}
    for role in ("requirements", "layout"):
        raw = _read(samples / f"{role}-response.json")
        CandidatePayload.model_validate_json(raw)
        bodies[role] = raw.decode("utf-8")
        hashes[role] = hashlib.sha256(raw).hexdigest()
    targets = DisplayTargets.model_validate_json(
        _read(root / "backend/examples/display-targets-three-sizes.json")
    )
    output.mkdir()  # Parent must exist; never overwrite or merge a previous run.
    (output / "environment.json").write_text(environment.model_dump_json(by_alias=True, indent=2))
    (output / "fixture-inputs.json").write_text(json.dumps(hashes, indent=2))
    client = _ReplayClient(bodies)
    service = LocalTaskService(
        output / "tasks",
        profile=root / "backend/examples/profile-static-three-sizes.json",
        template=template,
        template_manifest=root / "schemas/examples/v0.1/source-manifest.json",
        client_factory=lambda: client,
        config=config,
    )
    submitted = service.submit(
        SubmitCommand(
            description=description,
            idempotency_key="fixed-response-workflow-v1",
            sizes=["2x2", "2x4", "4x4"],
            display_targets=targets,
            max_model_calls=2,
        )
    )
    final = await service.advance(submitted.request_id)
    (output / "final-task.json").write_text(final.model_dump_json(by_alias=True, indent=2))
    status: Literal["PASS", "FAIL", "BLOCKED", "WAITING_INPUT", "CANCELLED"] = "FAIL"
    digest = None
    if final.state == "COMPLETED":
        if client.calls != ["requirements", "layout"] or final.model_calls_reserved != 2:
            raise PortError("REPLAY_BUDGET_MISMATCH", "Replay must use exactly two fixture calls")
        bundle = output / "evidence.zip"
        export_bundle(service, final.request_id, bundle)
        digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
        status = "PASS"
    elif final.state == "BLOCKED_ENVIRONMENT":
        status = "BLOCKED"
    elif final.state in ("WAITING_INPUT", "CANCELLED"):
        status = final.state
    result = ReproductionResult(
        status=status,
        environment=environment,
        task=final,
        fixture_calls=client.calls,
        bundle_sha256=digest,
    )
    (output / "result.json").write_text(result.model_dump_json(by_alias=True, indent=2))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Replay fixed responses and really build three sizes"
    )
    for name in ("project-root", "output", "deveco-contents", "sdk-root"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--example", choices=get_args(Example), default="study")
    args = parser.parse_args()
    try:
        result = asyncio.run(
            reproduce(
                args.project_root,
                args.output,
                ToolchainConfig(args.deveco_contents, args.sdk_root),
                example=args.example,
            )
        )
        print(result.model_dump_json(by_alias=True, indent=2))
        return {"PASS": 0, "FAIL": 1, "BLOCKED": 2, "WAITING_INPUT": 3, "CANCELLED": 1}[
            result.status
        ]
    except (ValueError, OSError, PortError) as exc:
        print(
            json.dumps(
                {
                    "status": "BLOCKED",
                    "error": {"code": getattr(exc, "code", "REPRODUCTION_SETUP_ERROR")},
                }
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
