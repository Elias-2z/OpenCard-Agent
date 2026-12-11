"""Persistent multi-size flow with local HTTP fixtures, never paid model calls."""

import asyncio
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import httpx
import pytest

from opencard.agents import DeepSeekClient
from opencard.agents.roles import OWNED
from opencard.contracts import CardSpec, LayoutSpec, parse_contract
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import PortError
from opencard.contracts.tasks import SubmitCommand
from opencard.generation import static as static_generation
from opencard.generation.text_repair import propose_text_repair
from opencard.orchestration import LocalTaskService

ROOT = Path(__file__).resolve().parents[3]
EXAMPLES = ROOT / "backend/examples"
FIXTURE = ROOT / "backend/tests/fixtures/static_three_sizes"
SIZES = ["2x2", "2x4", "4x4"]


def targets():
    return DisplayTargets.model_validate_json(
        (EXAMPLES / "display-targets-three-sizes.json").read_bytes()
    )


def candidates():
    bodies = []
    for role, kind in [("requirements", "card-spec"), ("layout", "layout-spec")]:
        raw = json.loads((FIXTURE / (kind + ".json")).read_text())
        bodies.append(
            {
                "status": "candidate",
                "payload": {k: v for k, v in raw.items() if k not in OWNED[role]},
            }
        )
    return bodies


def service_at(root, bodies=None, profile=None, config=None):
    calls = []
    bodies = candidates() if bodies is None else bodies

    def handler(req):
        calls.append(json.loads(req.content))
        return httpx.Response(
            200,
            json={
                "model": "fixture-only",
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(bodies[len(calls) - 1])},
                    }
                ],
            },
        )

    service = LocalTaskService(
        root,
        profile=profile or EXAMPLES / "profile-static-three-sizes.json",
        template=ROOT / "examples/baseline-card",
        template_manifest=ROOT / "schemas/examples/v0.1/source-manifest.json",
        client_factory=lambda: DeepSeekClient(
            "offline-test-credential", transport=httpx.MockTransport(handler)
        ),
        config=config,
    )
    return service, calls


def command(**changes):
    values = dict(
        description="本周学习：完成数据库实验，周五20:00截止；三个规格保留任务和截止时间。",
        idempotency_key="three",
        sizes=SIZES,
        display_targets=targets(),
    )
    values.update(changes)
    return SubmitCommand(**values)


def test_three_size_flow_persists_targets_refs_and_exports_real_generated_source(tmp_path):
    service, calls = service_at(tmp_path / "tasks")
    first = service.submit(command())
    assert not calls and first.model_calls_reserved == 0
    again, _ = service_at(service.root)
    assert again.submit(command()) == first
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT" and final.model_calls_reserved == 2
    assert len(calls) == 2
    assert all(
        c.status == "NOT_RUN" for c in final.checks if c.check_id in ("preview", "device_runtime")
    )
    for call in calls:
        context = json.loads(call["messages"][1]["content"])
        assert context["requestedSizes"] == SIZES
        assert context["displayTargets"] == targets().model_dump(mode="json", by_alias=True)
    layout_context = json.loads(calls[1]["messages"][1]["content"])
    assert set(layout_context["requiredBindings"]) == set(SIZES)
    for size, bindings in layout_context["requiredBindings"].items():
        expected = {
            (item["id"], field)
            for item in layout_context["cardSpec"]["information"]
            if size in item["requiredIn"]
            for field in item["fieldIds"]
        }
        assert {(item["informationId"], item["field"]) for item in bindings["show"]} == expected
    flow = service.root / "requests" / first.request_id / "flow"
    assert json.loads((flow / "user-input.json").read_text())["sizes"] == SIZES
    card = json.loads((flow / "card-spec.json").read_text())
    layout = json.loads((flow / "layout-spec.json").read_text())
    assert {v["size"] for v in layout["variants"]} == set(SIZES)
    assert layout["cardSpecRef"] in [r.model_dump(by_alias=True) for r in final.latest_artifacts]
    assert card["capabilityProfileRef"] in [
        r.model_dump(by_alias=True) for r in final.latest_artifacts
    ]
    archive = service.read_artifact(first.request_id, "source_archive")
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        config = json.loads(z.read("entry/src/main/resources/base/profile/form_config.json"))
        assert set(config["forms"][0]["supportDimensions"]) == {"2*2", "2*4", "4*4"}
    assert not any(r.kind == "hap" for r in final.latest_artifacts)
    restored, _ = service_at(service.root)
    assert restored.get(first.request_id) == final
    assert asyncio.run(restored.advance(first.request_id)) == final
    assert len(calls) == 2


@pytest.mark.parametrize(("bad_position", "bad_role"), [(0, "requirements"), (1, "layout")])
def test_invalid_agent_output_gets_one_reserved_correction(tmp_path, bad_position, bad_role):
    bodies = candidates()
    bodies.insert(bad_position, "invalid response envelope")
    service, calls = service_at(tmp_path / "tasks", bodies=bodies)
    first = service.submit(command(max_model_calls=3))
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"  # Local compiler is not configured.
    assert final.model_calls_reserved == len(calls) == 3
    assert "上次输出未通过协议校验" in calls[bad_position + 1]["messages"][0]["content"]
    flow = service.root / "requests" / first.request_id / "flow"
    report = json.loads((flow / "model-flow-report.json").read_text())
    assert [item["role"] for item in report["model_calls"]].count(bad_role) == 2
    assert (flow / "source").is_dir()


def test_two_call_budget_does_not_retry_invalid_output(tmp_path):
    service, calls = service_at(tmp_path / "tasks", bodies=["invalid response envelope"])
    first = service.submit(command())
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "FAILED" and final.error_code == "INVALID_AGENT_OUTPUT"
    assert final.model_calls_reserved == len(calls) == 1


def visual_candidates(scenario, *, logs=None):
    logs = logs or (
        ROOT / "docs/logs/deepseek-course-live-r2-20261117"
        if scenario == "course"
        else ROOT / "docs/logs/deepseek-varied-cards-20261117" / scenario
    )
    card = json.loads((logs / "card-spec.json").read_text())
    layout = json.loads((logs / "layout-agent-candidate.json").read_text())
    data = card["data"]
    requirements = {k: v for k, v in card.items() if k not in OWNED["requirements"]}
    requirements["data"] = {
        "source": data["source"],
        "entries": [
            {"id": f["id"], "label": f["label"], "value": data["sample"][f["id"]]}
            for f in data["fields"]
        ],
    }
    return data, [
        {"status": "candidate", "payload": requirements},
        {
            "status": "candidate",
            "payload": {k: v for k, v in layout.items() if k not in OWNED["layout"]},
        },
    ]


@pytest.mark.parametrize(
    (
        "scenario",
        "width",
        "height",
        "value",
        "description",
        "expected",
        "viewport_4x4",
        "expected_4x4",
    ),
    [
        ("meeting", 285.0, 132.0, None, "今日会议", "two_zone", None, "paired"),
        (
            "reading",
            285.0,
            132.0,
            "80/200页",
            "阅读计划",
            "native_reading_progress",
            None,
            "native_reading_progress",
        ),
        (
            "reading",
            285.0,
            132.0,
            "200/200页",
            "阅读计划",
            "native_reading_progress",
            None,
            "native_reading_progress",
        ),
        (
            "reading",
            285.0,
            118.0,
            "80/200页",
            "阅读计划",
            "two_zone",
            None,
            "native_reading_progress",
        ),
        ("reading", 285.0, 132.0, "80/0页", "阅读计划", "two_zone", None, "paired"),
        ("reading", 285.0, 132.0, "80/200页", "阅读计划，不加进度条", "two_zone", None, "paired"),
        ("reading", 148.0, 132.0, "80/200页", "阅读计划", None, None, "native_reading_progress"),
        (
            "reading",
            285.0,
            132.0,
            "80/200页",
            "阅读计划",
            "native_reading_progress",
            (208.0, 302.0),
            "native_reading_progress",
        ),
        (
            "reading",
            285.0,
            132.0,
            "80/200页",
            "阅读计划",
            "native_reading_progress",
            (285.0, 220.0),
            None,
        ),
    ],
)
def test_flow_selects_visual_components_and_preserves_fallback(
    tmp_path, scenario, width, height, value, description, expected, viewport_4x4, expected_4x4
):
    data, bodies = visual_candidates(scenario)
    if value is not None:
        requirements = bodies[0]["payload"]
        requirements["intent"] = "展示书名、阅读进度和本次阅读目标"
        # The field label carries the semantics even if the Agent chooses a different ID.
        for entry in requirements["data"]["entries"]:
            if entry["id"] == "reading_progress":
                entry.update(id="pages_read", value=value)
        requirements["information"][1]["fieldIds"] = ["pages_read"]
        data["fields"][1]["id"] = "pages_read"
        data["sample"].pop("reading_progress")
        data["sample"]["pages_read"] = value
        for variant in bodies[1]["payload"]["variants"]:
            variant["root"]["children"][2]["value"]["field"] = "pages_read"
    service, calls = service_at(tmp_path / "tasks", bodies=bodies)
    raw_targets = targets()
    overrides = {"2x4": {"width_vp": width, "height_vp": height}}
    if viewport_4x4 is not None:
        overrides["4x4"] = dict(zip(("width_vp", "height_vp"), viewport_4x4, strict=True))
    profiles = tuple(p.model_copy(update=overrides.get(p.size, {})) for p in raw_targets.profiles)
    first = service.submit(
        command(
            description=description,
            display_targets=raw_targets.model_copy(update={"profiles": profiles}),
        )
    )
    final = asyncio.run(service.advance(first.request_id))
    assert len(calls) == final.model_calls_reserved == 2
    flow = service.root / "requests" / first.request_id / "flow"
    assert json.loads((flow / "card-spec.json").read_text())["data"] == data
    assert json.loads(calls[1]["messages"][1]["content"])["cardSpec"]["data"] == data
    assert final.state == "BLOCKED_ENVIRONMENT"
    audit = json.loads((flow / "text-capacity.json").read_text())
    assert not audit["visualVerified"]
    assert audit["presentation"]["2x2"].startswith("focus_")
    assert audit["presentation"].get("2x4") == expected
    assert audit["presentation"].get("4x4") == expected_4x4
    progress_sizes = [
        size
        for size, mode in (("2x4", expected), ("4x4", expected_4x4))
        if mode and mode.endswith("_progress")
    ]
    assert audit["readingProgressSizes"] == progress_sizes
    assert audit["readingProgressField"] == ("pages_read" if progress_sizes else None)
    card = parse_contract("card-spec", (flow / "card-spec.json").read_bytes())
    original = parse_contract("layout-spec", (flow / "layout-agent-candidate.json").read_bytes())
    accepted = parse_contract("layout-spec", (flow / "layout-spec.json").read_bytes())
    assert isinstance(card, CardSpec)
    assert isinstance(original, LayoutSpec) and isinstance(accepted, LayoutSpec)
    baseline = propose_text_repair(
        card, original, raw_targets.model_copy(update={"profiles": profiles})
    )
    if expected_4x4 is None:
        assert accepted.variants[2] == baseline.layout.variants[2]
    assert accepted.variants[1].root.type == ("row" if expected == "two_zone" else "column")
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    compact, rest = ui.split("} else if (this.dimension === 3) {")
    wide, square = rest.split("} else {")
    assert "Progress({" not in compact
    current = "200" if value == "200/200页" else "80"
    assert (f"Progress({{ value: {current}, total: 200" in wide) == ("2x4" in progress_sizes)
    assert (f"Progress({{ value: {current}, total: 200" in square) == ("4x4" in progress_sizes)
    assert ("Row({" in square) == (expected_4x4 in ("paired", "native_reading_progress"))
    assert ("reading_surface" in square) == (expected_4x4 == "native_reading_progress")
    for section in (wide, square):
        if "reading_surface" in section:
            percent = "100" if current == "200" else "40"
            assert f'Span("{percent}")' in section and 'Span("%")' in section
            assert f'Span("{current}")' in section
            assert json.dumps(" / 200 页") in section
    if expected_4x4 == "native_reading_progress":
        assert json.dumps("今晚目标") in square
    if scenario == "meeting":
        assert 'Text("15:00")' in square
        assert json.dumps("线上会议", ensure_ascii=True) in square


def test_square_meeting_gives_a_long_location_full_width(tmp_path):
    _, bodies = visual_candidates("meeting")
    location = "上海总部研发中心三楼东侧会议室"
    for entry in bodies[0]["payload"]["data"]["entries"]:
        if entry["id"] == "meeting_location":
            entry["value"] = location
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    request = service.submit(command(description=f"项目评审，今天15:00，地点{location}。"))
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"
    flow = service.root / "requests" / request.request_id / "flow"
    audit = json.loads((flow / "text-capacity.json").read_text())
    assert audit["presentation"]["4x4"] == "grouped"
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    square = ui.rsplit("} else {", 1)[1]
    assert "Row({" not in square
    assert json.dumps(location, ensure_ascii=True) in square.replace(r"\u2060", "")


@pytest.mark.parametrize("ambiguous", [False, True])
def test_generic_three_size_adaptation_preserves_values_and_priority(tmp_path, ambiguous):
    fixtures = ROOT / "workflows/card-generation/example/pickup"
    bodies = [
        json.loads((fixtures / f"{role}-response.json").read_text())
        for role in ("requirements", "layout")
    ]
    card = bodies[0]["payload"]
    location = "学校创新实践中心西侧二楼自助取件区"
    card["data"]["entries"][2]["value"] = location
    if ambiguous:
        card["information"][0]["priority"] = "primary"
    service, calls = service_at(tmp_path / "tasks", bodies=bodies)
    request = service.submit(
        command(description=f"取件提醒：校园快递，取件码681930，取件点{location}。")
    )
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT" and len(calls) == 2
    flow = service.root / "requests" / request.request_id / "flow"
    audit = json.loads((flow / "text-capacity.json").read_text())
    expected = {} if ambiguous else {"2x2": "focus_title", "2x4": "text_fallback", "4x4": "grouped"}
    assert audit["presentation"] == expected
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert ui.count('Text("681930")') == 3
    assert ui.replace(r"\u2060", "").count(json.dumps(location, ensure_ascii=True)) == 3
    assert ui.count(json.dumps("取件码", ensure_ascii=True)) == (0 if ambiguous else 2)
    assert "Progress({" not in ui


@pytest.mark.parametrize("wide_change", [None, "label", "value", "title"])
def test_text_fallback_keeps_task_labels_when_deadlines_match(
    tmp_path, monkeypatch, wide_change
):
    fixture = ROOT / "workflows/card-generation/example/pickup"
    bodies = [
        json.loads((fixture / f"{role}-response.json").read_bytes())
        for role in ("requirements", "layout")
    ]
    requirements = bodies[0]["payload"]
    requirements["title"] = "三周学习计划"
    plan, first, second = requirements["data"]["entries"]
    plan.update(label="学习计划", value=requirements["title"])
    first.update(label="数据库实验截止", value="第三周周五20:00")
    second.update(label="课程设计截止", value=first["value"])
    for item, entry in zip(requirements["information"], (plan, first, second), strict=True):
        item["label"] = entry["label"]
    for variant in bodies[1]["payload"]["variants"]:
        variant["root"]["children"][0]["value"]["literal"] = requirements["title"]
    if wide_change:
        emit = static_generation.emit_text_fallback

        def emit_changed_text(plan, size, level):
            lines = emit(plan, size, level)
            if size != "2x4":
                return lines
            if wide_change == "title":
                return [*lines, f"Text({json.dumps(requirements['title'])})"]
            removed = second["label"] if wide_change == "label" else first["value"]
            literal = json.dumps(removed)[1:-1]
            return [line.replace(literal, "") for line in lines]

        monkeypatch.setattr(static_generation, "emit_text_fallback", emit_changed_text)
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    request = service.submit(command(description="三周计划，分别显示两个任务和截止时间。"))
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"

    flow = service.root / "requests" / request.request_id / "flow"
    audit = json.loads((flow / "source-display-audit.json").read_bytes())
    assert audit["visualVerified"] is False
    by_size = {item["size"]: item for item in audit["sizes"]}
    assert by_size["2x2"]["status"] == by_size["4x4"]["status"] == "PASS"
    if wide_change:
        assert by_size["2x4"]["status"] == "FAIL"
        expected = {
            "label": [{"code": "REQUIRED_TEXT_LABEL_MISSING", "fieldId": second["id"]}],
            "value": [
                {"code": "REQUIRED_TEXT_VALUE_MISSING", "fieldId": entry["id"]}
                for entry in (first, second)
            ],
            "title": [{"code": "DUPLICATE_CARD_TITLE"}],
        }
        assert by_size["2x4"]["issues"] == expected[wide_change]
        reports = [
            json.loads(service.read_artifact(request.request_id, ref.artifact_id, ref.revision))
            for ref in final.latest_artifacts
            if ref.kind == "raw_log"
        ]
        assert audit in reports
    else:
        assert by_size["2x4"]["status"] == "PASS"
        ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
        wide = ui.split("} else if (this.dimension === 3) {")[1].split("} else {")[0]
        assert wide.count(json.dumps(requirements["title"])) == 1
        assert wide.count(json.dumps(first["value"])[1:-1]) == 2
        assert all(json.dumps(entry["label"])[1:-1] in wide for entry in (first, second))


@pytest.mark.parametrize("focus", ["book", "deadline"])
def test_plain_fallback_uses_the_declared_focus(tmp_path, focus):
    fixture = ROOT / "workflows/card-generation/example/pickup"
    bodies = [
        json.loads((fixture / f"{role}-response.json").read_text())
        for role in ("requirements", "layout")
    ]
    requirements = bodies[0]["payload"]
    requirements["title"] = "归还提醒"
    values = {
        "parcel_name": ("书名", "《软件测试案例集》", "book"),
        "pickup_code": ("截止时间", "周五 16:30 前", "deadline"),
        "pickup_station": ("归还地点", "南馆借还处", "place"),
    }
    for entry in requirements["data"]["entries"]:
        label, value, _ = values[entry["id"]]
        entry.update(label=label, value=value)
    for item in requirements["information"]:
        label, _, role = values[item["fieldIds"][0]]
        item.update(label=label, priority="primary" if role == focus else "secondary")
    for variant in bodies[1]["payload"]["variants"]:
        variant["root"]["children"][0]["value"]["literal"] = "归还提醒"
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    request = service.submit(command(description="只用纯文字，三个尺寸保留书名、时间和地点。"))
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"
    flow = service.root / "requests" / request.request_id / "flow"
    audit = json.loads((flow / "text-capacity.json").read_text())
    assert audit["presentation"] == dict.fromkeys(("2x2", "2x4", "4x4"), "text_fallback")
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    compact, rest = ui.split("} else if (this.dimension === 3) {")
    wide = rest.split("} else {")[0]
    balanced_book = json.dumps("《软件测试\n案例集》")
    assert balanced_book in compact and balanced_book in wide
    large = ui.split("} else {")[1]
    book = json.dumps(values["parcel_name"][1])
    assert book in large
    assert json.dumps(values["pickup_station"][1]) in large
    if focus == "deadline":
        assert 'Span("16:30").fontSize(47)' in large
        assert f"Span({json.dumps(' 前')})" in large
    else:
        assert f"Text({book}).fontSize(27).fontWeight(700)" in large
        assert json.dumps(values["pickup_code"][1]) in large


@pytest.mark.parametrize("long_book", [False, True])
def test_square_reading_preserves_a_long_goal_in_the_native_progress_layout(tmp_path, long_book):
    _, bodies = visual_candidates("reading")
    card = bodies[0]["payload"]
    card["intent"] = "展示书名、阅读进度和本次阅读目标"
    card["sizes"] = ["4x4"]
    goal = "今晚读完第三章并整理读书笔记，再复习上周划线的段落"
    for info in card["information"]:
        info["requiredIn"] = ["4x4"]
    for entry in card["data"]["entries"]:
        if entry["id"] == "session_goal":
            entry["value"] = goal
        if long_book and entry["id"] == "book_title":
            entry["value"] = "深入理解计算机系统与程序设计实践"
    bodies[1]["payload"]["variants"] = bodies[1]["payload"]["variants"][2:]
    square = targets()
    square = square.model_copy(
        update={"sizes": ("4x4",), "profiles": tuple(p for p in square.profiles if p.size == "4x4")}
    )
    service, calls = service_at(tmp_path / "tasks", bodies=bodies)
    request = service.submit(command(description="阅读计划", sizes=["4x4"], display_targets=square))
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT" and len(calls) == 2
    flow = service.root / "requests" / request.request_id / "flow"
    audit = json.loads((flow / "text-capacity.json").read_text())
    assert audit["presentation"] == {"4x4": "native_reading_progress"}
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert "reading_surface" in ui and "Progress({" in ui
    assert ".maxLines(2)" in ui
    assert json.dumps(goal, ensure_ascii=True) in ui


def test_reading_keeps_long_page_counts_in_the_native_progress_layout(tmp_path):
    _, bodies = visual_candidates("reading")
    card = bodies[0]["payload"]
    card["intent"] = "展示书名、阅读进度和本次阅读目标"
    for entry in card["data"]["entries"]:
        if entry["id"] == "reading_progress":
            entry["value"] = "123456/987654页"
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    task = service.submit(command(description="阅读计划，显示完整的已读页数和总页数。"))
    final = asyncio.run(service.advance(task.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"
    flow = service.root / "requests" / task.request_id / "flow"
    audit = json.loads((flow / "text-capacity.json").read_text())
    assert audit["presentation"] == dict.fromkeys(("2x4", "4x4"), "native_reading_progress")
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    compact, rest = ui.split("} else if (this.dimension === 3) {")
    wide, square = rest.split("} else {")
    assert "Progress({" not in compact
    for section in (wide, square):
        assert "reading_surface" in section
        assert "Progress({ value: 123456, total: 987654" in section
        assert 'Span("123456")' in section
        assert json.dumps(" / 987654 页") in section
    assert "Column({ space: 4 }) {\n            Text() {" in square


@pytest.mark.parametrize(
    ("current", "total", "label"),
    [
        (0, 200, "0"),
        (1, 9999, "<1"),
        (1, 100, "1"),
        (99, 100, "99"),
        (999, 1000, ">99"),
        (200, 200, "100"),
    ],
)
def test_reading_progress_labels_distinguish_exact_and_near_endpoints(
    tmp_path, current, total, label
):
    _, bodies = visual_candidates("reading")
    card = bodies[0]["payload"]
    card["intent"] = "展示书名、阅读进度和本次阅读目标"
    for entry in card["data"]["entries"]:
        if entry["id"] == "reading_progress":
            entry["value"] = f"{current}/{total}页"
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    task = service.submit(command(description="阅读计划，显示进度条和已读页数。"))
    final = asyncio.run(service.advance(task.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"
    flow = service.root / "requests" / task.request_id / "flow"
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    compact, rest = ui.split("} else if (this.dimension === 3) {")
    wide, square = rest.split("} else {")
    assert "Progress({" not in compact
    for section in (wide, square):
        assert "reading_surface" in section
        assert f"Progress({{ value: {current}, total: {total}" in section
        assert f'Span("{label}").fontSize(' in section and 'Span("%")' in section


def test_reading_normalizes_labeled_counts_for_display_and_preserves_the_source_field(tmp_path):
    _, bodies = visual_candidates("reading")
    card = bodies[0]["payload"]
    card["intent"] = "展示书名、阅读进度和本次阅读目标"
    value = "已读80页 / 全书200页"
    for entry in card["data"]["entries"]:
        if entry["id"] == "reading_progress":
            entry["value"] = value
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    task = service.submit(command(description="阅读计划，显示进度条和已读页数。"))
    final = asyncio.run(service.advance(task.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"
    flow = service.root / "requests" / task.request_id / "flow"
    accepted_card = json.loads((flow / "card-spec.json").read_text())
    assert accepted_card["data"]["sample"]["reading_progress"] == value
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert ui.count("Progress({ value: 80, total: 200") == 2
    assert ui.count('Span("40").fontSize(') == 2


@pytest.mark.parametrize(
    ("label", "value", "expects_progress"),
    [("已读", "80 页", True), ("当前页", "80 页", False), ("已读", "205 页", False)],
)
def test_reading_handles_separate_counts_without_treating_page_position_as_read(
    tmp_path, label, value, expects_progress
):
    _, bodies = visual_candidates("reading")
    card = bodies[0]["payload"]
    card["intent"] = "展示书名、页数和今晚目标"
    for entry in card["data"]["entries"]:
        if entry["id"] == "reading_progress":
            entry.update(label=label, value=value)
    card["data"]["entries"].append({"id": "total_pages", "label": "总页数", "value": "200 页"})
    card["information"].append(
        {
            "id": "total_info",
            "kind": "text",
            "label": "总页数",
            "fieldIds": ["total_pages"],
            "priority": "secondary",
            "requiredIn": ["2x2", "2x4", "4x4"],
        }
    )
    for variant in bodies[1]["payload"]["variants"]:
        size = variant["size"]
        nodes = variant["root"]["children"]
        nodes[:] = [node for node in nodes if "field" in node["value"]]
        nodes.append(
            {
                "id": f"total_{size}",
                "type": "text",
                "value": {"field": "total_pages", "format": "plain"},
                "informationId": "total_info",
                "maxLines": 1,
                "overflow": "wrap",
            }
        )
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    task = service.submit(command(description="阅读计划，保留所有页数和今晚目标。"))
    final = asyncio.run(service.advance(task.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"
    flow = service.root / "requests" / task.request_id / "flow"
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert ui.count("Progress({") == (2 if expects_progress else 0)
    if expects_progress:
        assert ui.count("Progress({ value: 80, total: 200") == 2


@pytest.mark.parametrize("failure", [None, "missing", "foreign"])
def test_grouped_text_information_requires_every_declared_field(tmp_path, failure):
    _, bodies = visual_candidates("reading")
    card = bodies[0]["payload"]
    card["intent"] = "保留书名、已读页数、总页数和核对目标。"
    next(e for e in card["data"]["entries"] if e["id"] == "reading_progress").update(
        label="已读页数", value="205页"
    )
    card["data"]["entries"].append({"id": "total_pages", "label": "总页数", "value": "200页"})
    item = next(i for i in card["information"] if i["id"] == "reading_progress")
    item["fieldIds"].append("total_pages")
    for variant in bodies[1]["payload"]["variants"]:
        size = variant["size"]
        if failure == "missing" and size == "2x4":
            continue
        variant["root"]["children"].append(
            {
                "id": f"total_{size}",
                "type": "text",
                "value": {
                    "field": "session_goal" if failure == "foreign" else "total_pages",
                    "format": "plain",
                },
                "informationId": item["id"],
                "maxLines": 1,
                "overflow": "wrap",
            }
        )
    service, calls = service_at(tmp_path / "tasks", bodies=bodies)
    task = service.submit(command(description=card["intent"]))
    final = asyncio.run(service.advance(task.request_id))
    flow = service.root / "requests" / task.request_id / "flow"
    context = json.loads(calls[1]["messages"][1]["content"])
    for size in SIZES:
        assert {
            binding["field"]
            for binding in context["requiredBindings"][size]["show"]
            if binding["informationId"] == item["id"]
        } == {"reading_progress", "total_pages"}
    if failure:
        assert final.state == "FAILED" and final.error_code == "INVALID_AGENT_OUTPUT"
        diagnostics = json.loads((flow / "agent-output-diagnostics.json").read_text())
        keywords = {issue["keyword"] for issue in diagnostics["issues"]}
        assert "INFORMATION_BINDING_INCOMPLETE" in keywords
        assert ("INFORMATION_BINDING_MISMATCH" in keywords) == (failure == "foreign")
    else:
        assert final.state == "BLOCKED_ENVIRONMENT"
        ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
        assert "Progress({" not in ui
        for value in ("205页", "200页"):
            assert ui.count(json.dumps(value)) == 3


@pytest.mark.parametrize("mode", ["automatic", "explicit", "text_only", "wrong_remaining"])
def test_training_progress_uses_native_bar_and_preserves_day_counts(tmp_path, mode):
    fixture = ROOT / "backend/tests/fixtures/activity_progress/observed-response.json"
    case = json.loads(fixture.read_text())
    description = case["description"]
    bodies = case["fixedResponses"]
    if mode == "explicit":
        description += "，最好做成进度条的形式"
    if mode == "text_only":
        description += "，只用文字，不画进度条"
    if mode == "wrong_remaining":
        bodies[0]["payload"]["data"]["sample"]["remaining"] = "18 天"
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    request = service.submit(command(description=description))
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"
    flow = service.root / "requests" / request.request_id / "flow"
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    small, wide, large = ui.split("} else")
    assert "Progress({" not in small
    if mode in {"automatic", "explicit"}:
        for section in (wide, large):
            assert "Progress({ value: 11, total: 30" in section
            assert json.dumps("剩余 19 天") in section
    else:
        assert "Progress({" not in ui


@pytest.mark.parametrize("slug", ["progress-c", "comparison-b", "progress-b", "trend-c"])
def test_final_acceptance_responses_preserve_content_and_select_components(tmp_path, slug):
    fixture = ROOT / "backend/tests/fixtures/final_acceptance" / f"{slug}.json"
    case = json.loads(fixture.read_text())
    service, _ = service_at(tmp_path / "tasks", bodies=case["fixedResponses"])
    request = service.submit(command(description=case["description"]))
    assert asyncio.run(service.advance(request.request_id)).state == "BLOCKED_ENVIRONMENT"
    flow = service.root / "requests" / request.request_id / "flow"
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    small, wide, large = ui.split("} else")
    if slug == "progress-c":
        assert ui.count(json.dumps("第11天")) == 3 and "Progress({" not in ui
        assert json.dumps("计划周期  30天") in wide
        assert json.dumps("实际完成  尚未统计") in wide
    elif slug == "comparison-b":
        assert "152.05" not in small
        assert all(section.count('"135.60"') == 1 for section in (small, wide, large))
        assert "42.30" in large and "93.30" in large
    elif slug == "progress-b":
        assert "Progress({" not in small
        assert all("Progress({ value: 7, total: 18" in section for section in (wide, large))
        assert json.dumps("未审核 · 11 份") in large
    else:
        for section in (wide, large):
            assert "Path().commands" in section and "M168.00" in section
            assert "L168.00" not in section and json.dumps("周三未记录")[1:-1] in section


def test_running_progress_reuses_matching_monthly_goal_and_captions(tmp_path):
    fixture = ROOT / "backend/tests/fixtures/activity_progress/observed-running-response.json"
    case = json.loads(fixture.read_text())
    service, _ = service_at(tmp_path / "tasks", bodies=case["fixedResponses"])
    request = service.submit(command(description=case["description"]))
    assert asyncio.run(service.advance(request.request_id)).state == "BLOCKED_ENVIRONMENT"
    flow = service.root / "requests" / request.request_id / "flow"
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    small, wide, large = ui.split("} else")
    assert "Progress({" not in small and json.dumps("11次") in small
    for section in (wide, large):
        assert "Progress({ value: 11, total: 20" in section
        assert json.dumps("本月目标 · 20 次") in section


@pytest.mark.parametrize("long_title", [False, True])
def test_course_reuses_text_components_across_sizes_without_progress(tmp_path, long_title):
    _, bodies = visual_candidates("course")
    assignment = "软件架构设计与数据库迁移方案综合课程报告" if long_title else "课程设计报告"
    for entry in bodies[0]["payload"]["data"]["entries"]:
        if entry["id"] == "assignment":
            entry["value"] = assignment
    service, calls = service_at(tmp_path / "tasks", bodies=bodies)
    request = service.submit(command(description=f"课程作业卡，作业是{assignment}，周五18:00截止"))
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT" and len(calls) == 2
    flow = service.root / "requests" / request.request_id / "flow"
    audit = json.loads((flow / "text-capacity.json").read_text())
    assert audit["presentation"] == (
        {"2x2": "focus_title", "4x4": "grouped"}
        if long_title
        else {"2x2": "focus_hero", "2x4": "two_zone", "4x4": "paired"}
    )
    assert audit["readingProgressSizes"] == []
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert "Progress({" not in ui
    assert ui.replace(r"\u2060", "").count(json.dumps(assignment, ensure_ascii=True)) == 3
    assert ui.count(json.dumps("周五18:00", ensure_ascii=True)) == (3 if long_title else 2)
    if not long_title:
        assert f"Text({json.dumps('周五', ensure_ascii=True)})" in ui
        assert 'Text("18:00")' in ui and ".fontSize(34)" in ui


@pytest.mark.parametrize(
    ("extra_literal", "title", "explicit_title", "expected_heading"),
    [
        (False, "数据库系统作业", False, "课程作业"),
        (True, "数据库系统作业", False, "课程作业"),
        (False, "实验报告提交提醒", False, "实验报告提交提醒"),
        (False, "数据库系统作业", True, "数据库系统作业"),
    ],
)
def test_live_course_layout_without_heading(
    tmp_path, extra_literal, title, explicit_title, expected_heading
):
    _, bodies = visual_candidates("course", logs=ROOT / "docs/logs/course-live-acceptance-20261119")
    bodies[0]["payload"]["title"] = title
    if extra_literal:
        bodies[1]["payload"]["variants"][1]["root"]["children"].append(
            {
                "type": "text",
                "id": "user_note",
                "value": {"literal": "记得提交"},
                "maxLines": 1,
                "overflow": "wrap",
            }
        )
    service, calls = service_at(tmp_path / "tasks", bodies=bodies)
    description = "数据库系统课程作业卡，三规格保留全部字段。"
    if explicit_title:
        description += f"标题用「{title}」。"
    request = service.submit(command(description=description))
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT" and len(calls) == 2
    flow = service.root / "requests" / request.request_id / "flow"
    audit = json.loads((flow / "text-capacity.json").read_text())
    expected = {"2x2": "focus_hero", "4x4": "paired"}
    if not extra_literal:
        expected["2x4"] = "two_zone"
    assert audit["presentation"] == expected
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assignment = json.dumps("事务隔离实验报告", ensure_ascii=True)
    joined_assignment = json.dumps("事务隔离实验报\u2060告", ensure_ascii=True)
    assert ui.count(assignment) == (2 if extra_literal else 1)
    assert ui.count(joined_assignment) == (1 if extra_literal else 2)
    assert ui.count(json.dumps("数据库系统", ensure_ascii=True)) == 3
    assert ui.count(json.dumps(expected_heading, ensure_ascii=True)) == (2 if extra_literal else 3)
    if title != expected_heading:
        assert json.dumps(title, ensure_ascii=True) not in ui
    assert json.loads((flow / "card-spec.json").read_text())["title"] == title
    assert ui.count(json.dumps("周日21:30", ensure_ascii=True)) == 2
    assert 'Text("21:30")' in ui
    assert "Progress({" not in ui
    assert (json.dumps("记得提交", ensure_ascii=True) in ui) == extra_literal


def test_default_single_size_can_highlight_reading_without_a_bar(tmp_path):
    _, bodies = visual_candidates("reading")
    card = bodies[0]["payload"]
    card["sizes"] = ["2x2"]
    for info in card["information"]:
        info["requiredIn"] = ["2x2"]
    bodies[1]["payload"]["variants"] = bodies[1]["payload"]["variants"][:1]
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    first = service.submit(command(description="阅读计划", sizes=["2x2"], display_targets=None))
    final = asyncio.run(service.advance(first.request_id))
    flow = service.root / "requests" / first.request_id / "flow"
    assert final.state == "BLOCKED_ENVIRONMENT"
    log = json.loads((flow / "presentation.json").read_text())
    assert log["presentation"] == {"2x2": "focus_hero"}
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert ".fontSize(22)" in ui and "Progress({" not in ui


@pytest.mark.parametrize(
    ("scenario", "field", "value", "mode", "lines", "focus_font"),
    [
        ("reading", "book_title", "深入理解计算机系统与程序设计实践", "focus_hero", 2, 22),
        (
            "meeting",
            "meeting_topic",
            "跨部门项目阶段验收与下一季度交付计划评审会议",
            "focus_title",
            3,
            16,
        ),
        (
            "reading",
            "book_title",
            "深入理解计算机系统与程序设计实践及面向复杂场景的软件工程架构与测试方法研究扩展版",
            None,
            0,
            0,
        ),
    ],
)
def test_small_card_long_required_text_wraps_or_stops_generation(
    tmp_path, scenario, field, value, mode, lines, focus_font
):
    _, bodies = visual_candidates(scenario)
    requirements = bodies[0]["payload"]
    requirements["sizes"] = ["2x2"]
    for info in requirements["information"]:
        info["requiredIn"] = ["2x2"]
    for entry in requirements["data"]["entries"]:
        if entry["id"] == field:
            entry["value"] = value
    bodies[1]["payload"]["variants"] = bodies[1]["payload"]["variants"][:1]
    small = targets()
    small = small.model_copy(
        update={"sizes": ("2x2",), "profiles": tuple(p for p in small.profiles if p.size == "2x2")}
    )
    service, calls = service_at(tmp_path / "tasks", bodies=bodies)
    request = service.submit(
        command(
            description=f"做张 2×2 卡片，必需信息包含{value}。",
            sizes=["2x2"],
            display_targets=small,
        )
    )
    final = asyncio.run(service.advance(request.request_id))
    assert len(calls) == final.model_calls_reserved == 2
    flow = service.root / "requests" / request.request_id / "flow"
    audit = json.loads((flow / "text-capacity.json").read_text())
    if mode is None:
        assert final.state == "WAITING_INPUT" and audit["status"] == "NEEDS_INPUT"
        assert "需要 6 行" in audit["issues"][0]["message"]
        assert not (flow / "source").exists() and not (flow / "layout-spec.json").exists()
        return
    assert final.state == "BLOCKED_ENVIRONMENT"  # Source succeeds without an SDK configuration.
    assert audit["presentation"] == {"2x2": mode}
    layout = json.loads((flow / "layout-spec.json").read_text())
    nodes = layout["variants"][0]["root"]["children"]
    wrapped = next(node for node in nodes if node["value"].get("field") == field)
    assert wrapped["maxLines"] == lines and wrapped["overflow"] == "wrap"
    focus_field = "reading_progress" if scenario == "reading" else "meeting_time"
    focus = next(node for node in nodes if node["value"].get("field") == focus_field)
    assert focus["maxLines"] == 1 and focus["style"]["color"] == "accent"
    if scenario == "reading":
        assert nodes.index(wrapped) < nodes.index(focus)
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert f".fontSize({focus_font})" in ui and "Progress({" not in ui
    assert json.dumps(value, ensure_ascii=True) in ui


@pytest.mark.parametrize(
    ("scenario", "field", "value", "mode", "root_type", "lines"),
    [
        ("reading", "session_goal", "今晚读20页", "native_reading_progress", "column", 1),
        (
            "reading",
            "session_goal",
            "今晚读完第三章并整理读书笔记",
            "native_reading_progress",
            "column",
            1,
        ),
        ("meeting", "meeting_location", "上海总部研发中心三楼会议室", "two_zone", "row", 2),
        (
            "meeting",
            "meeting_location",
            "上海总部研发中心三楼东侧跨部门联合评审视频会议室",
            None,
            "column",
            2,
        ),
    ],
)
def test_wide_cards_prioritize_complete_detail_when_space_is_tight(
    tmp_path, scenario, field, value, mode, root_type, lines
):
    _, bodies = visual_candidates(scenario)
    card = bodies[0]["payload"]
    card["sizes"] = ["2x4"]
    if scenario == "reading":
        card["intent"] = "展示书名、阅读进度和本次阅读目标"
    for info in card["information"]:
        info["requiredIn"] = ["2x4"]
    for entry in card["data"]["entries"]:
        if entry["id"] == field:
            entry["value"] = value
    bodies[1]["payload"]["variants"] = bodies[1]["payload"]["variants"][1:2]
    wide = targets()
    wide = wide.model_copy(
        update={"sizes": ("2x4",), "profiles": tuple(p for p in wide.profiles if p.size == "2x4")}
    )
    service, calls = service_at(tmp_path / "tasks", bodies=bodies)
    request = service.submit(
        command(
            description=f"制作静态卡片，必需信息包含{value}。",
            sizes=["2x4"],
            display_targets=wide,
        )
    )
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT" and len(calls) == 2
    flow = service.root / "requests" / request.request_id / "flow"
    audit = json.loads((flow / "text-capacity.json").read_text())
    assert audit["status"] == "WITHIN_ESTIMATE" and not audit["issues"]
    assert audit["presentation"] == ({"2x4": mode} if mode else {})
    accepted = json.loads((flow / "layout-spec.json").read_text())
    root = accepted["variants"][0]["root"]
    assert root["type"] == root_type
    nodes = root["children"][1]["children"] if root_type == "row" else root["children"]
    detail = next(node for node in nodes if node["value"].get("field") == field)
    assert detail["maxLines"] == lines and detail["overflow"] == "wrap"
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert ("Progress({" in ui) == (mode == "native_reading_progress")
    assert json.dumps(value, ensure_ascii=True) in ui.replace(r"\u2060", "")
    if scenario == "reading" and mode == "native_reading_progress":
        assert 'Span("80")' in ui and json.dumps(" / 200 页") in ui
    elif scenario == "reading":
        assert json.dumps("80/200页", ensure_ascii=True) in ui


def test_travel_candidate_uses_two_zone_2x4_and_reaches_codegen(tmp_path):
    logs = ROOT / "docs/logs/travel-single-entry-20261118"
    card = json.loads((logs / "card-spec.json").read_text())
    layout = json.loads((logs / "layout-agent-candidate.json").read_text())
    bodies = [
        {"status": "candidate", "payload": {k: v for k, v in value.items() if k not in OWNED[role]}}
        for role, value in (("requirements", card), ("layout", layout))
    ]
    service, calls = service_at(tmp_path / "tasks", bodies=bodies)
    first = service.submit(command(description="杭州、G1234、周六08:30、东站2号口"))
    final = asyncio.run(service.advance(first.request_id))
    flow = service.root / "requests" / first.request_id / "flow"
    assert len(calls) == final.model_calls_reserved == 2
    assert final.state == "BLOCKED_ENVIRONMENT"  # No SDK configured in offline fixture.
    capacity = json.loads((flow / "text-capacity.json").read_text())
    assert capacity["status"] == "WITHIN_ESTIMATE" and capacity["issues"] == []
    accepted = json.loads((flow / "layout-spec.json").read_text())
    wide = next(v for v in accepted["variants"] if v["size"] == "2x4")
    assert capacity["presentation"]["2x4"] == "two_zone"
    assert wide["root"]["type"] == "row"
    assert (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").is_file()


def test_travel_square_stacks_long_meeting_point_and_keeps_its_ending_together(tmp_path):
    samples = ROOT / "workflows/card-generation/example/travel"
    point = "杭州东站东广场地铁出口旁服务台"
    bodies = [
        json.loads((samples / f"{role}-response.json").read_text().replace("东站2号口", point))
        for role in ("requirements", "layout")
    ]
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    first = service.submit(command(description=f"周末出行，杭州、G1234、周六08:30、{point}。"))
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"
    flow = service.root / "requests" / first.request_id / "flow"
    audit = json.loads((flow / "text-capacity.json").read_text())
    assert audit["presentation"] == {"4x4": "grouped"} and audit["issues"] == []
    accepted = json.loads((flow / "layout-spec.json").read_text())
    wide = next(v for v in accepted["variants"] if v["size"] == "2x4")
    assert wide["root"]["type"] == "column"
    assert wide["padding"] == wide["root"]["gap"] == "sm"
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert ui.count(json.dumps(point, ensure_ascii=True)) == 2
    assert json.dumps(point[:-1] + "\u2060" + point[-1], ensure_ascii=True) in ui
    assert ui.count(json.dumps("周六08:30", ensure_ascii=True)) == 3


@pytest.mark.parametrize("kind", ["missing_variant", "missing_required", "wrong_requested_sizes"])
def test_incomplete_multisize_outputs_never_publish_source(tmp_path, kind):
    bodies = candidates()
    if kind == "missing_variant":
        bodies[1]["payload"]["variants"].pop()
    elif kind == "missing_required":
        bodies[1]["payload"]["variants"][2]["root"]["children"] = []
    else:
        bodies[0]["payload"]["sizes"] = ["2x2"]
        for item in bodies[0]["payload"]["information"]:
            item["requiredIn"] = ["2x2"]
    service, calls = service_at(tmp_path / "tasks", bodies)
    first = service.submit(command())
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "FAILED"
    assert len(calls) == (1 if kind == "wrong_requested_sizes" else 2)
    assert not any(
        r.kind in ("layout_spec", "source_manifest", "source_archive", "hap")
        for r in final.latest_artifacts
    )


def test_three_sizes_share_one_model_budget(tmp_path):
    service, calls = service_at(tmp_path / "tasks")
    first = service.submit(command(max_model_calls=1))
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT" and final.error_code == "MODEL_BUDGET_EXHAUSTED"
    assert len(calls) == 1 and final.model_calls_reserved == 1
    assert not any(r.kind in ("source_archive", "hap") for r in final.latest_artifacts)


@pytest.mark.parametrize(
    ("information_label", "expected_caption"),
    [("681930", "取件码"), ("取件681930", "取件码"), ("东门681930", "东门681930")],
)
def test_three_sizes_try_a_fitting_presentation_before_asking_to_shorten_text(
    tmp_path, information_label, expected_caption
):
    fixtures = ROOT / "workflows/card-generation/example/pickup"
    bodies = [
        json.loads((fixtures / f"{role}-response.json").read_text())
        for role in ("requirements", "layout")
    ]
    for node in bodies[1]["payload"]["variants"][0]["root"]["children"]:
        node["style"]["role"] = "hero"
    for item in bodies[0]["payload"]["information"]:
        if item["fieldIds"] == ["pickup_code"]:
            item["label"] = information_label
    service, calls = service_at(tmp_path / "tasks", bodies)
    request = service.submit(command(description=(fixtures / "description.txt").read_text()))
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT" and len(calls) == 2
    flow = service.root / "requests" / request.request_id / "flow"
    card = CardSpec.model_validate_json((flow / "card-spec.json").read_bytes())
    original = LayoutSpec.model_validate_json((flow / "layout-agent-candidate.json").read_bytes())
    assert list(propose_text_repair(card, original, targets()).issues_by_size) == ["2x2"]
    audit = json.loads((flow / "text-capacity.json").read_text())
    assert audit["status"] == "WITHIN_ESTIMATE" and audit["issues"] == []
    assert audit["presentation"]["2x2"] == "focus_hero"
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert ui.count('Text("681930")') == ui.count(f"Text({json.dumps(expected_caption)})") == 3


def test_parallel_times_keep_their_labels_when_the_card_is_compacted(tmp_path):
    fixtures = ROOT / "workflows/card-generation/example/pickup"
    bodies = [
        json.loads((fixtures / f"{role}-response.json").read_text())
        for role in ("requirements", "layout")
    ]
    card = bodies[0]["payload"]
    card["data"]["entries"][0].update(label="报到", value="18:10")
    card["data"]["entries"][1].update(label="开练", value="18:30")
    card["information"][0]["priority"] = "primary"
    service, calls = service_at(tmp_path / "tasks", bodies)
    request = service.submit(command(description="排练卡同时突出报到18:10和开练18:30。"))
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT" and len(calls) == 2
    flow = service.root / "requests" / request.request_id / "flow"
    audit = json.loads((flow / "text-capacity.json").read_text())
    assert audit["textContextSizes"] == SIZES and audit["issues"] == []
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    for label, value in (("报到", "18:10"), ("开练", "18:30")):
        assert ui.count(f"Text({json.dumps(label)})") == ui.count(f'Text("{value}")') == 3


def test_three_size_long_input_still_requires_clarification_and_retry_keeps_sizes(tmp_path):
    bodies = candidates()
    bodies[0]["payload"]["data"]["sample"]["task"] = "重要任务必须完整保留" * 20
    service, calls = service_at(tmp_path / "tasks", bodies)
    first = service.submit(command())
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "WAITING_INPUT" and final.error_code == "TEXT_LAYOUT_NEEDS_CLARIFICATION"
    assert len(calls) == 2
    assert not any(
        r.kind in ("source_manifest", "source_archive", "hap") for r in final.latest_artifacts
    )
    child = service.retry_capacity(
        first.request_id, description="完成数据库实验，周五截止", idempotency_key="concise"
    )
    with service._db() as db:
        saved = SubmitCommand.model_validate_json(
            db.execute("SELECT body FROM tasks WHERE request_id=?", (child.request_id,)).fetchone()[
                0
            ]
        )
    assert saved.sizes == SIZES and saved.display_targets == targets()
    assert len(calls) == 2 and child.model_calls_reserved == 0
    assert service.get(first.request_id) == final


def test_legacy_profile_does_not_admit_candidate_sizes(tmp_path):
    service, calls = service_at(
        tmp_path / "tasks", profile=ROOT / "backend/tests/fixtures/smoke_static_2x2/profile.json"
    )
    with pytest.raises(PortError) as error:
        service.submit(command())
    assert error.value.code == "UNSUPPORTED_CAPABILITY" and not calls
    with service._db() as db:
        assert db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0


def test_cancel_three_size_task_before_execution_spends_nothing(tmp_path):
    service, calls = service_at(tmp_path / "tasks")
    first = service.submit(command())
    cancelled = service.cancel(first.request_id, "offline test")
    assert asyncio.run(service.advance(first.request_id)) == cancelled
    assert cancelled.state == "CANCELLED" and not calls


def test_cli_three_size_submission_without_credentials(tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "opencard.orchestration.cli",
            "--root",
            str(tmp_path / "tasks"),
            "--profile",
            str(EXAMPLES / "profile-static-three-sizes.json"),
            "--template",
            str(ROOT / "examples/baseline-card"),
            "--template-manifest",
            str(ROOT / "schemas/examples/v0.1/source-manifest.json"),
            "submit",
            "--description",
            "学习任务卡",
            "--idempotency-key",
            "cli-three",
            "--sizes",
            *SIZES,
            "--display-targets",
            str(EXAMPLES / "display-targets-three-sizes.json"),
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0
    view = json.loads(result.stdout)
    assert view["state"] == "RECEIVED" and view["modelCallsReserved"] == 0


@pytest.mark.parametrize("sizes", [["4x4"], ["2x4", "4x4"]])
def test_selected_subset_reaches_generation_without_unrequested_dimensions(tmp_path, sizes):
    bodies = candidates()
    bodies[0]["payload"]["sizes"] = sizes
    for item in bodies[0]["payload"]["information"]:
        item["requiredIn"] = [s for s in item["requiredIn"] if s in sizes]
    bodies[1]["payload"]["variants"] = [
        v for v in bodies[1]["payload"]["variants"] if v["size"] in sizes
    ]
    raw = targets().model_dump()
    raw["sizes"] = tuple(sizes)
    raw["profiles"] = tuple(p for p in raw["profiles"] if p["size"] in sizes)
    selected = DisplayTargets.model_validate(raw)
    service, calls = service_at(tmp_path / "tasks", bodies)
    first = service.submit(command(sizes=sizes, display_targets=selected))
    final = asyncio.run(service.advance(first.request_id))
    assert len(calls) == 2 and final.state == "BLOCKED_ENVIRONMENT"
    assert any(r.kind == "source_archive" for r in final.latest_artifacts)
    with zipfile.ZipFile(
        io.BytesIO(service.read_artifact(first.request_id, "source_archive"))
    ) as z:
        config = json.loads(z.read("entry/src/main/resources/base/profile/form_config.json"))
        assert set(config["forms"][0]["supportDimensions"]) == {s.replace("x", "*") for s in sizes}


def test_saved_live_duplicate_layout_stops_before_capacity_and_publishes_diagnostics(tmp_path):
    logs = ROOT / "docs/logs/deepseek-course-live-20261117"
    bodies = []
    for role, name in [
        ("requirements", "card-spec.json"),
        ("layout", "layout-agent-candidate.json"),
    ]:
        value = json.loads((logs / name).read_text())
        bodies.append(
            {
                "status": "candidate",
                "payload": {k: v for k, v in value.items() if k not in OWNED[role]},
            }
        )
    service, calls = service_at(tmp_path / "tasks", bodies=bodies)
    first = service.submit(command())
    final = asyncio.run(service.advance(first.request_id))
    assert final.state == "FAILED" and final.error_code == "DUPLICATE_NODE_ID"
    assert len(calls) == final.model_calls_reserved == 2
    flow = service.root / "requests" / first.request_id / "flow"
    diagnostics = json.loads((flow / "layout-id-diagnostics.json").read_text())
    assert len(diagnostics["issues"]) == 10
    assert diagnostics["issues"][0]["location"] == "/variants/1/root/id"
    assert not (flow / "text-capacity.json").exists() and not (flow / "source").exists()
    assert not {r.kind for r in final.latest_artifacts} & {
        "layout_spec",
        "source_manifest",
        "source_archive",
        "hap",
    }
    accepted = [
        json.loads(service.read_artifact(first.request_id, r.artifact_id, r.revision))
        for r in final.latest_artifacts
        if r.kind == "raw_log"
    ]
    assert diagnostics in accepted
    assert asyncio.run(service.advance(first.request_id)) == final and len(calls) == 2
    original = json.loads((logs / "final-task.json").read_text())
    assert original["state"] == "FAILED" and original["errorCode"] == "INVALID_LAYOUT"


@pytest.mark.parametrize(
    ("label", "value", "instruction", "has_bar", "has_icons"),
    [
        ("任务进度", "3/8项", "", True, False),
        ("审核进度", "3/8份", "", True, False),
        ("任务进度", "3/8项", "不用图标", True, False),
        ("任务进度", "3/8项", "纯文字", False, False),
        ("任务进度", "9/8项", "", False, True),
        ("取件码", "003681", "", False, True),
    ],
)
def test_generic_component_selection_uses_semantics_and_user_preferences(
    tmp_path, label, value, instruction, has_bar, has_icons
):
    fixtures = ROOT / "workflows/card-generation/example/pickup"
    bodies = [
        json.loads((fixtures / f"{role}-response.json").read_text())
        for role in ("requirements", "layout")
    ]
    card = bodies[0]["payload"]
    card["data"]["entries"][1].update(label=label, value=value)
    card["information"][1]["label"] = label
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    request = service.submit(command(description=f"{label}{value}，{instruction}"))
    asyncio.run(service.advance(request.request_id))
    flow = service.root / "requests" / request.request_id / "flow"
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    compact, wider = ui.split("} else if (this.dimension === 3) {")
    wide, square = wider.split("} else {")
    assert "Progress({" not in compact and "Shape()" not in compact
    assert ("Progress({" in wide) == has_bar
    assert ("Progress({" in square) == has_bar
    assert ("Shape()" in square) == has_icons
    if has_bar:
        for section in (wide, square):
            assert "Progress({ value: 3, total: 8" in section
            assert "app.color.reading_track" in section
        assert f"Text({json.dumps(value)})" in compact
        for section in (compact, wide, square):
            for entry in (card["data"]["entries"][0], card["data"]["entries"][2]):
                assert json.dumps(entry["value"])[1:-1] in section
    else:
        assert ui.count(f"Text({json.dumps(value)})") == 3
    if label == "取件码":
        assert ".fontFamily('monospace')" in square


@pytest.mark.parametrize(
    ("scenario", "extra", "expected"),
    [
        ("study-trend", "", "line_chart"),
        ("temperature-trend", "", "line_chart"),
        ("temperature-trend", "单数列", "line_chart"),
        ("temperature-trend", "数列名称不同", "line_chart"),
        ("temperature-trend", "带单位说明", "line_chart"),
        ("temperature-trend", "带额外说明", "text_native_trend_unavailable"),
        ("temperature-trend", "带小数缺测", "line_chart"),
        ("temperature-trend", "重复缺测备注", "line_chart"),
        ("temperature-trend", "矛盾读数备注", "text_native_trend_unavailable"),
        ("temperature-trend", "重复日期范围", "line_chart"),
        ("temperature-trend", "不同日期范围", "text_native_trend_unavailable"),
        ("temperature-trend", "跨月日期", "line_chart"),
        ("temperature-trend", "跨月跳日", "text_no_suitable_series"),
        ("study-trend", "只用文字", "text_requested_or_no_trend_intent"),
        ("study-trend", "单点", "text_no_suitable_series"),
        ("study-trend", "不等间隔", "text_no_suitable_series"),
    ],
)
def test_static_trend_keeps_exact_records_and_selects_by_size(tmp_path, scenario, extra, expected):
    fixtures = ROOT / "workflows/card-generation/example" / scenario
    bodies = [
        json.loads((fixtures / f"{role}-response.json").read_text())
        for role in ("requirements", "layout")
    ]
    points = bodies[0]["payload"]["data"]["entries"][1]["value"]
    if extra in {"单数列", "数列名称不同", "带单位说明", "带额外说明"}:
        bodies[0]["payload"]["data"]["entries"][0].update(label="周日", value="−1°C")
        bodies[0]["payload"]["data"]["entries"][1]["unit"] = "摄氏度"
        bodies[0]["payload"]["information"][0]["requiredIn"] = ["2x2"]
        for variant in bodies[1]["payload"]["variants"][1:]:
            variant["root"]["children"] = [
                node
                for node in variant["root"]["children"]
                if node.get("informationId") != "sunday"
            ]
            variant["omittedInformation"] = [
                {"informationId": "sunday", "reason": "完整数列已含周日读数"}
            ]
            if extra in {"带单位说明", "带额外说明"}:
                unit_note = "单位：摄氏度" if extra == "带单位说明" else "海淀区观测点"
                variant["root"]["children"].append(
                    {
                        "id": "unit_" + variant["size"],
                        "type": "text",
                        "value": {"literal": unit_note},
                        "maxLines": 1,
                        "overflow": "wrap",
                    }
                )
    if extra in {"数列名称不同", "带单位说明", "带额外说明"}:
        bodies[0]["payload"]["data"]["entries"][1]["label"] = "整周气温"
    if extra in {"重复日期范围", "不同日期范围"}:
        bodies[0]["payload"]["data"]["entries"][0].update(label="周日气温", value="−1°C")
        for variant in bodies[1]["payload"]["variants"][1:]:
            caption = "周一至周日" if extra == "重复日期范围" else "周二至周日"
            variant["root"]["children"].insert(
                2,
                {
                    "id": "range_" + variant["size"],
                    "type": "text",
                    "value": {"literal": caption},
                    "maxLines": 1,
                    "overflow": "wrap",
                },
            )
    if extra in {"跨月日期", "跨月跳日"}:
        dates = ["2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02"]
        if extra == "跨月跳日":
            dates[-1] = "2026-12-03"
        points[:] = [
            {"label": day, "value": value}
            for day, value in zip(dates, [-3.75, None, 1.25, 2], strict=True)
        ]
        bodies[0]["payload"]["data"]["entries"][0]["value"] = dates[-1] + " 2 °C"
    if extra == "带小数缺测":
        points[0]["value"] = -3.75
        points[3]["value"] = None
        points[5]["value"] = 1.25
    if extra in {"重复缺测备注", "矛盾读数备注"}:
        points[2]["value"] = None
        req = bodies[0]["payload"]
        note = "未记录" if extra == "重复缺测备注" else "0°C"
        req["data"]["entries"].append({"id": "wed", "label": "周三记录", "value": note})
        req["information"].append(
            {
                "id": "wed_info",
                "fieldIds": ["wed"],
                "label": "周三记录",
                "kind": "text",
                "priority": "tertiary",
                "requiredIn": ["2x4", "4x4"],
            }
        )
        for variant in bodies[1]["payload"]["variants"]:
            if variant["size"] == "2x2":
                variant["omittedInformation"].append(
                    {"informationId": "wed_info", "reason": "小卡只显示周日"}
                )
                continue
            variant["root"]["children"].append(
                {
                    "id": "wed_" + variant["size"],
                    "type": "text",
                    "value": {"field": "wed", "format": "plain"},
                    "informationId": "wed_info",
                    "maxLines": 1,
                    "overflow": "wrap",
                }
            )
    if extra == "单点":
        points[:] = points[-1:]
    if extra == "不等间隔":
        points[5]["label"] = "下周六"
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    request = service.submit(
        command(description=(fixtures / "description.txt").read_text() + extra)
    )
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"
    flow = service.root / "requests" / request.request_id / "flow"
    assert json.loads((flow / "card-spec.json").read_text())["data"]["sample"]["series"] == points
    audit = json.loads((flow / "text-capacity.json").read_text())
    assert audit["trendPresentation"] == {"2x2": "compact_text", "2x4": expected, "4x4": expected}
    assert audit["nativeTrendSizes"] == (["2x4", "4x4"] if expected == "line_chart" else [])
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert ui.count("Path().commands") == (2 if expected == "line_chart" else 0)
    if extra == "带单位说明":
        assert json.dumps("单位：摄氏度") not in ui
        assert json.dumps(" °C") in ui
    if extra == "带额外说明":
        assert json.dumps("海淀区观测点") in ui
    if extra == "单数列":
        small, wide, large = ui.split("} else")
        assert "temporal_trend_surface" in small and json.dumps("周日") in small
        for section in (wide, large):
            assert "temporal_trend_surface" in section
            assert json.dumps(" °C") in section
    if extra == "带小数缺测":
        _, wide, large = re.split(r"} else(?: if \(this.dimension === 3\))? \{", ui, maxsplit=2)
        assert "height: '42px'" in wide
        assert "height: '72px'" in large
        for section in (wide, large):
            assert 'Text("-3.75")' in section
            assert 'Text("1.25")' in section
            assert json.dumps("—") in section
            assert "M154.29" in section and "L154.29" not in section
    if extra == "跨月日期":
        assert ui.count('Text("11/29")') == ui.count('Text("12/2")') == 2
        assert ui.count(json.dumps("本周气温 · 2026年")[1:-1]) == 2
    if extra == "重复缺测备注":
        assert json.dumps("— 周三未记录") in ui
    if extra == "矛盾读数备注":
        assert json.dumps("0°C") in ui
    if extra == "跨月跳日":
        assert "2026-12-03" in ui and "2026-11-29" in ui
    if scenario == "study-trend" and not extra:
        # Friday starts a new stroke at the center of the fifth of seven cells.
        assert ui.count("M154.29") == 2
        assert "L154.29" not in ui
        assert "temporal_trend_surface" in ui


@pytest.mark.parametrize(
    ("sample", "case", "wide", "large"),
    [
        ("day-schedule", "", "schedule_list", "timeline"),
        ("day-schedule", "横卡重复首项", "schedule_list", "timeline"),
        ("day-schedule", "长名称", "text_no_suitable_timeline", "timeline"),
        ("day-schedule", "五项", "text_no_suitable_timeline", "timeline"),
        ("class-schedule", "", "timeline", "timeline"),
        ("class-schedule", "同时", "timeline", "timeline"),
        ("class-schedule", "未知", "text_no_suitable_timeline", "text_no_suitable_timeline"),
        ("day-schedule", "纯文字", "text_requested", "text_requested"),
        ("class-schedule", "长事项", "text_timeline_capacity", "text_timeline_capacity"),
    ],
)
def test_schedule_selection_preserves_events_in_every_required_size(
    tmp_path, sample, case, wide, large
):
    fixtures = ROOT / "workflows/card-generation/example" / sample
    bodies = [
        json.loads((fixtures / f"{role}-response.json").read_text())
        for role in ("requirements", "layout")
    ]
    entries = bodies[0]["payload"]["data"]["entries"][0]["value"]
    if case == "同时":
        entries[1]["time"] = entries[0]["time"]
    if case == "未知":
        entries[1]["time"] = None
    if case == "长名称":
        entries[1]["event"] = "到北楼综合实验室归还拍摄设备"
    if case == "五项":
        entries.extend([{"time": "16:00", "event": "讨论"}, {"time": "18:00", "event": "归档"}])
    if case == "横卡重复首项":
        bodies[0]["payload"]["information"][0]["requiredIn"].append("2x4")
        small, wide_variant, _ = bodies[1]["payload"]["variants"]
        summary = small["root"]["children"][1].copy()
        summary["id"] = "v2x4_first_summary"
        wide_variant["root"]["children"].insert(1, summary)
        wide_variant["omittedInformation"] = []
    if case == "长事项":
        entries[1]["event"] = "在西区创新实验楼的三层综合会议室参加跨团队项目阶段验收评审与讨论"
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    request = service.submit(command(description=(fixtures / "description.txt").read_text() + case))
    result = asyncio.run(service.advance(request.request_id))
    assert result.state == ("WAITING_INPUT" if case == "长事项" else "BLOCKED_ENVIRONMENT")
    flow = service.root / "requests" / request.request_id / "flow"
    assert (
        json.loads((flow / "card-spec.json").read_text())["data"]["sample"]["schedule"] == entries
    )
    audit = json.loads((flow / "text-capacity.json").read_text())["timelinePresentation"]
    assert audit == {"2x2": "compact_text", "2x4": wide, "4x4": large}
    if case == "长事项":
        assert not (flow / "source").exists()
        return
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    compact, rest = ui.split("} else if (this.dimension === 3) {")
    assert "Circle()" not in compact
    if sample == "day-schedule" and not case:
        assert 'Text("09:00")' in compact
        assert "Text(" + json.dumps(entries[0]["event"]) + ")" in compact
        assert "temporal_schedule_surface" in compact
    if case == "长名称":
        large_ui = rest.split("} else {")[1]
        assert "temporal_schedule_surface" in large_ui
        assert large_ui.count(".maxLines(2)") == 1
    if case == "五项":
        large_ui = rest.split("} else {")[1]
        assert "temporal_schedule_surface" in large_ui
        assert large_ui.count("Circle()") == 5
    for variant, expected in zip(rest.split("} else {"), (wide, large), strict=True):
        if expected == "schedule_list":
            assert variant.count("Divider()") == 2
            assert "temporal_schedule_surface" in variant
            if case == "横卡重复首项":
                assert variant.count('Text("09:00")') == 1
        assert variant.count("Circle()") == (len(entries) if expected == "timeline" else 0)
        for entry in entries:
            assert json.dumps(entry["event"])[1:-1] in variant
            assert (entry["time"] or json.dumps("时间未提供")[1:-1]) in variant


def test_long_secondary_pickup_falls_back_only_where_needed(tmp_path):
    fixture = ROOT / "workflows/card-generation/example/pickup-entries"
    bodies = [
        json.loads((fixture / f"{role}-response.json").read_text())
        for role in ("requirements", "layout")
    ]
    value = "北区图书馆创新实践中心二楼自助取件区靠近东侧通道服务柜台 · 007-0831"
    bodies[0]["payload"]["data"]["entries"][1]["value"] = value
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    request = service.submit(command(description=bodies[0]["payload"]["intent"]))
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"
    flow = service.root / "requests" / request.request_id / "flow"
    audit = json.loads((flow / "text-capacity.json").read_text())
    assert audit["presentation"] == {
        "2x2": "entry_list",
        "2x4": "entry_list",
        "4x4": "text_fallback",
    }
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    small, wide, large = ui.split("} else")
    assert "03-0216" in small and "007-0831" not in small
    address, code = value.split(" · ")
    assert "card_entry_background" in wide and json.dumps(address) in wide and code in wide
    assert "fallback_background" in large and json.dumps(value) in large


def test_pickup_uses_list_when_required_rows_share_an_information_item(tmp_path):
    fixture = ROOT / "workflows/card-generation/example/pickup-entries"
    bodies = [
        json.loads((fixture / f"{role}-response.json").read_text())
        for role in ("requirements", "layout")
    ]
    information = bodies[0]["payload"]["information"]
    information[0]["requiredIn"] = ["2x2"]
    information[1:] = [
        {
            "id": "pickup_list",
            "kind": "text",
            "label": "全部待取包裹",
            "fieldIds": ["entry_1", "entry_2", "entry_3"],
            "priority": "primary",
            "requiredIn": ["2x4", "4x4"],
        }
    ]
    acceptance = bodies[0]["payload"]["acceptance"]
    acceptance[1]["targetId"] = "pickup_list"
    acceptance.pop()
    for variant in bodies[1]["payload"]["variants"]:
        if variant["size"] == "2x2":
            variant["omittedInformation"] = [{"informationId": "pickup_list", "reason": "只看首项"}]
            continue
        variant["omittedInformation"] = [{"informationId": "entry_1", "reason": "已在列表中绑定"}]
        for node in variant["root"]["children"]:
            if "informationId" in node:
                node["informationId"] = "pickup_list"
    service, _ = service_at(tmp_path / "tasks", bodies=bodies)
    request = service.submit(command(description=(fixture / "description.txt").read_text()))
    final = asyncio.run(service.advance(request.request_id))
    assert final.state == "BLOCKED_ENVIRONMENT"
    flow = service.root / "requests" / request.request_id / "flow"
    audit = json.loads((flow / "text-capacity.json").read_text())
    assert audit["presentation"] == dict.fromkeys(SIZES, "entry_list")
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    small, wide, square = ui.split("} else")
    assert "03-0216" in small and "07-0831" not in small
    for section in (wide, square):
        assert section.index("03-0216") < section.index("07-0831") < section.index("02-0148")
    assert 'Text("03-0216").fontSize(38)' in square
