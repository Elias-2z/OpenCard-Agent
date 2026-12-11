"""Reproduce both long-text recovery paths with fixed responses and real SDK builds."""

import argparse
import asyncio
import json
from pathlib import Path

from opencard.agents.roles import OWNED
from opencard.contracts.base import Size
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import ToolchainConfig
from opencard.contracts.tasks import SubmitCommand
from opencard.execution.doctor import inspect_environment
from opencard.orchestration import LocalTaskService
from opencard.orchestration.bundle import export_bundle, verify_bundle
from opencard.workflows.reproduce import _ReplayClient

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "backend/tests/fixtures/adaptation_scenarios"
COMPACT_TEXT = "完成需求分析模块设计数据库实现与集成测试整理实验结果和提交说明"


def fixture(size: Size, *, concise: bool = False) -> _ReplayClient:
    card = json.loads((FIXTURES / "long-card.json").read_text())
    layout = json.loads((FIXTURES / "long-layout.json").read_text())
    card["sizes"] = [size]
    for item in card["information"]:
        item["requiredIn"] = [size] if size in item["requiredIn"] else []
    if concise:
        card["data"]["sample"]["task"] = COMPACT_TEXT
    layout["variants"] = [v for v in layout["variants"] if v["size"] == size]
    return _ReplayClient(
        {
            "requirements": json.dumps(
                {
                    "status": "candidate",
                    "payload": {
                        key: value
                        for key, value in card.items()
                        if key not in OWNED["requirements"]
                    },
                },
                ensure_ascii=False,
            ),
            "layout": json.dumps(
                {
                    "status": "candidate",
                    "payload": {
                        key: value for key, value in layout.items() if key not in OWNED["layout"]
                    },
                },
                ensure_ascii=False,
            ),
        }
    )


def targets(size: Size) -> DisplayTargets:
    raw = json.loads((ROOT / "backend/examples/display-targets-three-sizes.json").read_text())
    raw["sizes"] = [size]
    raw["profiles"] = [profile for profile in raw["profiles"] if profile["size"] == size]
    return DisplayTargets.model_validate_json(json.dumps(raw))


async def replay(output: Path, config: ToolchainConfig) -> int:
    environment = inspect_environment(config)
    if environment.status != "PASS":
        print(environment.model_dump_json(by_alias=True, indent=2))
        return 2
    output.mkdir()
    (output / "environment.json").write_text(environment.model_dump_json(by_alias=True, indent=2))
    original = json.loads((FIXTURES / "long-card.json").read_text())["data"]["sample"]["task"]
    clients = [fixture("2x2"), fixture("2x4"), fixture("2x2", concise=True)]
    queued = iter(clients)
    service = LocalTaskService(
        output / "tasks",
        profile=ROOT / "backend/examples/profile-static-three-sizes.json",
        template=ROOT / "examples/baseline-card",
        template_manifest=ROOT / "schemas/examples/v0.1/source-manifest.json",
        client_factory=lambda: next(queued),
        config=config,
    )

    def submit(size: Size, key: str) -> str:
        return service.submit(
            SubmitCommand(
                description=f"本周学习：{original}。周五 20:00，完整保留正文和截止时间。",
                idempotency_key=key,
                sizes=[size],
                display_targets=targets(size),
                max_model_calls=2,
            )
        ).request_id

    parent = await service.advance(submit("2x2", "original-2x2"))
    (output / "original.json").write_text(parent.model_dump_json(by_alias=True, indent=2))
    if parent.state != "WAITING_INPUT" or parent.error_code != "TEXT_LAYOUT_NEEDS_CLARIFICATION":
        return 1
    parent_history = service.history(parent.request_id)

    wide = await service.advance(submit("2x4", "original-2x4"))
    child = service.retry_capacity(
        parent.request_id,
        description=f"本周学习：{COMPACT_TEXT}。截止时间周五 20:00，必需保留任务正文和截止时间。",
        idempotency_key="concise-2x2",
    )
    if child.retry_of_request_id != parent.request_id or child.model_calls_reserved:
        return 1
    compact = await service.advance(child.request_id)
    for name, view, expected in (
        ("original-2x4", wide, original),
        ("concise-2x2", compact, COMPACT_TEXT),
    ):
        (output / f"{name}.json").write_text(view.model_dump_json(by_alias=True, indent=2))
        if view.state != "COMPLETED":
            continue
        flow = service.root / "requests" / view.request_id / "flow"
        sample = json.loads((flow / "card-spec.json").read_text())["data"]["sample"]
        if sample["task"] != expected or sample["deadline"] != "周五 20:00":
            return 1
        archive = output / f"{name}.zip"
        export_bundle(service, view.request_id, archive)
        verify_bundle(archive)
    parent_preserved = (
        service.get(parent.request_id) == parent
        and service.history(parent.request_id) == parent_history
    )
    passed = (
        parent_preserved
        and wide.state == compact.state == "COMPLETED"
        and all(client.calls == ["requirements", "layout"] for client in clients)
    )
    result = {
        "passed": passed,
        "original": parent.request_id,
        "originalState": parent.state,
        "wider": wide.request_id,
        "widerState": wide.state,
        "concise": compact.request_id,
        "conciseState": compact.state,
        "parentPreserved": parent_preserved,
        "fixtureCalls": sum(len(client.calls) for client in clients),
        "paidModelCalls": 0,
    }
    (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("output", "deveco-contents", "sdk-root"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(
        asyncio.run(replay(args.output, ToolchainConfig(args.deveco_contents, args.sdk_root)))
    )
