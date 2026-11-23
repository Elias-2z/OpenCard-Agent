"""Persistent multi-size flow with local HTTP fixtures, never paid model calls."""

import asyncio
import io
import json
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
            "two_zone_progress",
            None,
            "paired_progress",
        ),
        ("reading", 285.0, 118.0, "80/200页", "阅读计划", "two_zone", None, "paired_progress"),
        ("reading", 285.0, 132.0, "80/0页", "阅读计划", "two_zone", None, "paired"),
        ("reading", 285.0, 132.0, "80/200页", "阅读计划，不加进度条", "two_zone", None, "paired"),
        ("reading", 148.0, 132.0, "80/200页", "阅读计划", None, None, "paired_progress"),
        (
            "reading",
            285.0,
            132.0,
            "80/200页",
            "阅读计划",
            "two_zone_progress",
            (208.0, 302.0),
            "grouped",
        ),
        (
            "reading",
            285.0,
            132.0,
            "80/200页",
            "阅读计划",
            "two_zone_progress",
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
    assert accepted.variants[1].root.type == ("row" if expected else "column")
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    compact, rest = ui.split("} else if (this.dimension === 3) {")
    wide, square = rest.split("} else {")
    assert "Progress({" not in compact
    assert ("Progress({ value: 80, total: 200" in wide) == ("2x4" in progress_sizes)
    assert ("Progress({ value: 80, total: 200" in square) == ("4x4" in progress_sizes)
    assert ("Row({" in square) == (expected_4x4 in ("paired", "paired_progress"))
    assert ('Text("40%")' in square) == (expected_4x4 == "paired_progress")
    if expected_4x4 == "paired_progress":
        assert json.dumps(value, ensure_ascii=True) in square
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
    expected = {} if ambiguous else {"2x2": "focus_title", "4x4": "grouped"}
    assert audit["presentation"] == expected
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert ui.count('Text("681930")') == 3
    assert ui.replace(r"\u2060", "").count(json.dumps(location, ensure_ascii=True)) == 3
    assert ui.count(json.dumps("取件码", ensure_ascii=True)) == (0 if ambiguous else 2)
    assert "Progress({" not in ui


@pytest.mark.parametrize("long_book", [False, True])
def test_square_reading_falls_back_without_losing_a_long_goal(tmp_path, long_book):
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
    assert audit["presentation"] == ({} if long_book else {"4x4": "grouped_progress"})
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert "Row({" not in ui and ("Progress({" in ui) == (not long_book)
    assert json.dumps(goal, ensure_ascii=True) in ui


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
    assert nodes[1]["maxLines"] == 1 and nodes[1]["style"]["color"] == "accent"
    ui = (flow / "source/entry/src/main/ets/widget/pages/WidgetCard.ets").read_text()
    assert f".fontSize({focus_font})" in ui and "Progress({" not in ui
    assert json.dumps(value, ensure_ascii=True) in ui


@pytest.mark.parametrize(
    ("scenario", "field", "value", "mode", "root_type", "lines"),
    [
        ("reading", "session_goal", "今晚读20页", "two_zone_progress", "row", 1),
        ("reading", "session_goal", "今晚读完第三章并整理读书笔记", "two_zone", "row", 2),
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
    assert ("Progress({" in ui) == (mode == "two_zone_progress")
    assert json.dumps(value, ensure_ascii=True) in ui.replace(r"\u2060", "")
    if scenario == "reading":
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
