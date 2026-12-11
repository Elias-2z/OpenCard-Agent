"""Offline model fixtures -> persistent task -> real SDK build, no provider access.

Run using backend's Python environment. Requires a NEW output directory.
"""

import argparse
import asyncio
import json
from pathlib import Path

import httpx

from opencard.agents import DeepSeekClient
from opencard.agents.roles import OWNED
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import ToolchainConfig
from opencard.contracts.tasks import SubmitCommand
from opencard.orchestration import LocalTaskService


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--deveco-contents", type=Path, required=True)
    parser.add_argument("--sdk-root", type=Path, required=True)
    args = parser.parse_args()
    root, output = args.project_root.resolve(), args.output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Output directory must be new")
    bodies = []
    for role, kind in [("requirements", "card-spec"), ("layout", "layout-spec")]:
        raw = json.loads(
            (root / "backend/tests/fixtures/static_three_sizes" / f"{kind}.json").read_text()
        )
        bodies.append(
            {
                "status": "candidate",
                "payload": {k: v for k, v in raw.items() if k not in OWNED[role]},
            }
        )
    calls = []

    def handle(request):
        calls.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "model": "offline-fixture",
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(bodies[len(calls) - 1])},
                    }
                ],
            },
        )

    examples = root / "backend/examples"
    service = LocalTaskService(
        output,
        profile=examples / "profile-static-three-sizes.json",
        template=root / "examples/baseline-card",
        template_manifest=root / "schemas/examples/v0.1/source-manifest.json",
        client_factory=lambda: DeepSeekClient(
            "offline-fixture-not-a-real-key", transport=httpx.MockTransport(handle)
        ),
        config=ToolchainConfig(args.deveco_contents, args.sdk_root),
    )
    targets = DisplayTargets.model_validate_json(
        (examples / "display-targets-three-sizes.json").read_bytes()
    )
    submitted = service.submit(
        SubmitCommand(
            description="本周学习：完成数据库实验，周五20:00截止；三规格保留任务和截止时间。",
            idempotency_key="offline-three-sizes",
            sizes=["2x2", "2x4", "4x4"],
            display_targets=targets,
        )
    )
    final = asyncio.run(service.advance(submitted.request_id))
    (output / "final-task.json").write_text(final.model_dump_json(by_alias=True, indent=2) + "\n")
    (output / "fixture-model-calls.json").write_text(
        json.dumps(calls, ensure_ascii=False, indent=2) + "\n"
    )
    # Read every accepted artifact using the ordinary request-local receipt/hash checks.
    for ref in final.latest_artifacts:
        service.read_artifact(final.request_id, ref.artifact_id, ref.revision)
    assert len(calls) == 2 and final.model_calls_reserved == 2
    assert all(
        check.status == "NOT_RUN"
        for check in final.checks
        if check.check_id in ("preview", "device_runtime")
    )
    if final.state == "COMPLETED":
        (output / "delivered.hap").write_bytes(service.read_artifact(final.request_id, "hap"))
        (output / "delivered-source.zip").write_bytes(
            service.read_artifact(final.request_id, "source_archive")
        )
    print(final.model_dump_json(by_alias=True))
    return 0 if final.state == "COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
