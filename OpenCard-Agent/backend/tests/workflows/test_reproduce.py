"""Offline wrapper tests; no synthetic build can certify real SDK success."""

import asyncio
import json
import sys
from pathlib import Path

import pytest

from opencard.contracts.internal import PortError, ToolchainConfig, ToolchainProbe
from opencard.contracts.model import ModelRequest
from opencard.execution.doctor import EnvironmentReport
from opencard.execution.types import ProcessOutcome
from opencard.workflows.reproduce import _ReplayClient, main, reproduce

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ToolchainConfig(Path("/missing/deveco"), Path("/missing/sdk"))


def report(status):
    return EnvironmentReport(
        status=status,
        host={},
        toolchain=ToolchainProbe(available=status == "PASS", versions={}, issues=[]),
        model_key_status="NOT_CHECKED",
        issues=[],
    )


def test_blocked_preflight_prevents_task_input_loading_and_directory_creation(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        "opencard.workflows.reproduce.inspect_environment", lambda _: report("BLOCKED")
    )
    result = asyncio.run(reproduce(tmp_path / "no-repository", tmp_path / "new", CONFIG))
    assert result.status == "BLOCKED" and result.task is None and not result.fixture_calls
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("symlink", [False, True])
def test_existing_output_or_symlink_never_overwritten(tmp_path, symlink):
    output = tmp_path / "existing"
    if symlink:
        output.symlink_to(tmp_path / "absent")
    else:
        output.mkdir()
        (output / "user.txt").write_text("keep")
    with pytest.raises(PortError) as error:
        asyncio.run(reproduce(ROOT, output, CONFIG))
    assert error.value.code == "OUTPUT_EXISTS"
    assert output.is_symlink() if symlink else (output / "user.txt").read_text() == "keep"


def test_new_output_inside_template_is_rejected(tmp_path):
    root = tmp_path / "project"
    template = root / "examples/baseline-card"
    template.mkdir(parents=True)
    with pytest.raises(PortError) as error:
        asyncio.run(reproduce(root, template / "new", CONFIG))
    assert error.value.code == "UNSAFE_PATH" and not list(template.iterdir())


def test_duplicate_candidate_keys_rejected_before_creating_output(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "opencard.workflows.reproduce.inspect_environment", lambda _: report("PASS")
    )
    sample = tmp_path / "project/workflows/card-generation/example"
    sample.mkdir(parents=True)
    (sample / "requirements-response.json").write_text('{"status":"candidate","status":"other"}')
    with pytest.raises(ValueError):
        asyncio.run(reproduce(tmp_path / "project", tmp_path / "new", CONFIG))
    assert not (tmp_path / "new").exists()


def test_replay_is_ordered_bounded_and_always_test_evidence():
    client = _ReplayClient({"requirements": "first", "layout": "second"})

    def request(role):
        return ModelRequest(role=role, system_prompt="", user_prompt="")

    with pytest.raises(PortError):
        asyncio.run(client.generate(request("layout")))
    first = asyncio.run(client.generate(request("requirements")))
    second = asyncio.run(client.generate(request("layout")))
    assert [first.content, second.content] == ["first", "second"]
    assert first.execution_kind == second.execution_kind == "test" and first.attempts == 1
    with pytest.raises(PortError):
        asyncio.run(client.generate(request("requirements")))
    assert client.calls == ["requirements", "layout"]


def test_cancelled_replay_does_not_consume_response():
    class Cancelled:
        def is_cancelled(self):
            return True

    client = _ReplayClient({"requirements": "first", "layout": "second"})
    with pytest.raises(PortError) as error:
        asyncio.run(
            client.generate(
                ModelRequest(role="requirements", system_prompt="", user_prompt=""), Cancelled()
            )
        )
    assert error.value.code == "CANCELLED" and not client.calls


@pytest.mark.parametrize("build_failure", [False, True])
@pytest.mark.parametrize(
    "example",
    [
        "study",
        "travel",
        "reading",
        "course",
        "meeting",
        "pickup",
        "supply",
        "assignment-metric",
        "balance-metric",
        "course-entries",
        "pickup-entries",
        "defense-checklist",
        "study-comparison",
        "bill-comparison",
    ],
)
def test_real_generation_and_task_registration_keep_blocked_or_failed_builds(
    tmp_path, monkeypatch, build_failure, example
):
    from opencard.agents import DeepSeekClient
    from opencard.orchestration import LocalTaskService

    monkeypatch.setattr(
        "opencard.workflows.reproduce.inspect_environment", lambda _: report("PASS")
    )
    monkeypatch.setattr(
        DeepSeekClient, "from_env", lambda: pytest.fail("No provider client allowed")
    )
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    if build_failure:
        monkeypatch.setattr(
            "opencard.execution.hvigor.HvigorBuildRunner.probe",
            lambda *args: ToolchainProbe(available=True, versions={}, issues=[]),
        )

        async def fail_process(*args, **kwargs):
            return ProcessOutcome(1, True)

        monkeypatch.setattr("opencard.execution.process.LocalProcessRunner.run", fail_process)
    result = asyncio.run(reproduce(ROOT, tmp_path / "run", CONFIG, example=example))
    assert result.status == ("FAIL" if build_failure else "BLOCKED")
    assert result.fixture_calls == ["requirements", "layout"]
    assert result.task.model_calls_reserved == result.task.max_model_calls == 2
    assert not (tmp_path / "run/evidence.zip").exists() and result.bundle_sha256 is None
    assert (tmp_path / "run/result.json").exists()
    service = LocalTaskService(
        tmp_path / "run/tasks",
        profile=ROOT / "backend/examples/profile-static-three-sizes.json",
        template=ROOT / "examples/baseline-card",
        template_manifest=ROOT / "schemas/examples/v0.1/source-manifest.json",
        client_factory=lambda: pytest.fail("No provider"),
    )
    assert service.get(result.task.request_id) == result.task
    assert result.task.preview_reports == []
    assert all(c.status == "NOT_RUN" for c in result.task.checks if c.check_id != "build")
    flow = service.root / "requests" / result.task.request_id / "flow"
    if example in ("reading", "course", "meeting", "pickup"):
        audit = json.loads((flow / "text-capacity.json").read_text())
        assert audit["presentation"] == (
            {
                "2x2": "focus_hero",
                "2x4": "native_reading_progress",
                "4x4": "native_reading_progress",
            }
            if example == "reading"
            else {"2x2": "focus_hero", "2x4": "two_zone", "4x4": "paired"}
        )
        ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
        assert ui.count("Progress({") == (2 if example == "reading" else 0)
        assert ui.count('Span("40")') == (2 if example == "reading" else 0)
        assert ui.count('Span("%")') == (2 if example == "reading" else 0)
        assert ('Text("18:00")' in ui) == (example == "course")
        assert ('Text("15:00")' in ui) == (example == "meeting")
    if example in ("course-entries", "pickup-entries"):
        audit = json.loads((flow / "text-capacity.json").read_text())
        assert audit["presentation"] == dict.fromkeys(("2x2", "2x4", "4x4"), "entry_list")
        ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
        small, wide, large = ui.split("} else")
        if example == "course-entries":
            assert "08:30" in small and "302" in small and "10:15" not in small
            assert all(time in wide and time in large for time in ("08:30", "10:15", "14:00"))
            assert "302" not in wide and all(room in large for room in ("302", "205", "401"))
        else:
            codes = ("03-0216", "07-0831", "02-0148")
            assert codes[0] in small and codes[1] not in small and codes[2] not in small
            for source in (wide, large):
                assert [source.index(code) for code in codes] == sorted(
                    source.index(code) for code in codes
                )
    if example in ("defense-checklist", "study-comparison", "bill-comparison"):
        audit = json.loads((flow / "text-capacity.json").read_text())
        mode = "entry_list" if example == "defense-checklist" else "comparison"
        assert audit["presentation"] == dict.fromkeys(("2x2", "2x4", "4x4"), mode)
        ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
        small, wide, large = ui.split("} else")
        if example == "defense-checklist":
            assert "1 " in small and "1 " in large and "1 " not in wide
            for value in ("打印讲稿", "待准备"):
                assert json.dumps(value)[1:-1] in small
            assert wide.count(r"\u2713") == large.count(r"\u2713") == 2
        else:
            assert "Span(" in small and "Span(" in wide and "Span(" in large
            if example == "bill-comparison":
                for source in (small, wide, large):
                    assert "86.40" in source and "104.20" in source
                assert "59.00" not in small and "59.00" in large and "27.40" in large
    if example == "balance-metric":
        audit = json.loads((flow / "text-capacity.json").read_text())
        assert audit["presentation"] == dict.fromkeys(("2x2", "2x4", "4x4"), "metric")
        ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
        assert ui.count('Span("125.50")') == 3
        assert "Divider()" not in ui
        assert "Blank()" not in ui
        small, wide, large = ui.split("} else")
        assert ".textAlign(TextAlign.Center)" in large
        for block in (small, wide):
            assert json.dumps("本月")[1:-1] in block
        assert json.dumps("本月打印余额")[1:-1] in large
    if example == "assignment-metric":
        audit = json.loads((flow / "text-capacity.json").read_text())
        assert audit["presentation"] == dict.fromkeys(("2x2", "2x4", "4x4"), "metric")
        assert audit["metricFields"] == dict.fromkeys(("2x2", "2x4", "4x4"), "pending")
        ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
        assert ui.count('Span("2")') == 3
        small, wide, large = ui.split("} else")
        assert "18:00" not in small and "20:00" not in small + wide
        assert "18:00" in wide and "18:00" in large and "20:00" in large
        assert "Divider().vertical(true)" in wide
        assert large.count(".textAlign(TextAlign.End)") == 2
        assert large.count("Blank().width('100%').height(1)") == 2
        assert large.count(".backgroundColor($r('app.color.card_metric_detail_rule'))") == 2
        assert '18:00").fontSize(12)' in large and '20:00").fontSize(12)' in large
    if example == "travel":
        card = json.loads((flow / "card-spec.json").read_text())
        expected = {"杭州", "G1234", "周六08:30", "东站2号口"}
        sample = card["data"]["sample"]
        layout = json.loads((flow / "layout-spec.json").read_text())
        assert set(sample.values()) == expected
        assert {v["size"] for v in layout["variants"]} == {"2x2", "2x4", "4x4"}
        for variant in layout["variants"]:
            nodes = variant["root"]["children"]
            if variant["size"] == "4x4":
                assert [len(section["children"]) for section in nodes] == [3, 2, 2]
                nodes = [node for section in nodes for node in section["children"]]
            elif variant["size"] == "2x4":
                assert variant["root"]["type"] == "row"
                assert [
                    [
                        node["value"]["field"]
                        for node in section["children"]
                        if "field" in node["value"]
                    ]
                    for section in nodes
                ] == [["destination", "train_no"], ["depart_time", "meeting_point"]]
                nodes = [node for section in nodes for node in section["children"]]
            values = {sample.get(node["value"].get("field")) for node in nodes}
            assert expected <= values
        audit = json.loads((flow / "text-capacity.json").read_text())
        assert audit["presentation"] == {"2x4": "two_zone", "4x4": "paired"}
        ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
        assert 'Text("08:30")' in ui and "Progress({" not in ui


def test_cli_blocked_environment_returns_two_and_no_task(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "reproduce",
            "--project-root",
            str(ROOT),
            "--output",
            str(tmp_path / "new"),
            "--deveco-contents",
            str(tmp_path / "missing-ide"),
            "--sdk-root",
            str(tmp_path / "missing-sdk"),
        ],
    )
    assert main() == 2
    value = json.loads(capsys.readouterr().out)
    assert value["status"] == "BLOCKED" and value["task"] is None and value["fixtureCalls"] == []
    assert not list(tmp_path.iterdir())
