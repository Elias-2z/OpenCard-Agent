"""Select proven static card presentations after the layout role has finished."""

import re
from dataclasses import dataclass, field
from typing import Literal

from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.base import Size
from opencard.contracts.display import DisplayTargets, TargetDisplayProfile
from opencard.contracts.layout import (
    Column,
    FieldText,
    LiteralText,
    Node,
    NodeStyle,
    Row,
    Text,
    Variant,
)
from opencard.validation import check_layout_coverage

from .reading_progress import group_label_value_sections, page_ratio
from .text_repair import propose_text_repair

Role = Literal["hero", "title"]
Mode = Literal[
    "focus_hero",
    "focus_title",
    "two_zone",
    "two_zone_progress",
    "paired",
    "paired_progress",
    "grouped",
    "grouped_progress",
]
NamedScenario = Literal["reading", "meeting", "course", "travel"]
Scenario = NamedScenario | Literal["generic"]
RECIPES: dict[NamedScenario, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "reading": (
        ("book_title", ("书名",)),
        ("reading_progress", ("阅读进度", "已读页数")),
        ("session_goal", ("本次目标", "阅读目标", "本次阅读目标")),
    ),
    "meeting": (
        ("meeting_topic", ("会议主题",)),
        ("meeting_time", ("会议时间", "开始时间")),
        ("meeting_location", ("会议地点",)),
    ),
    "course": (
        ("course", ("课程", "课程名称")),
        ("deadline", ("截止时间", "作业截止时间")),
        ("assignment", ("作业", "作业名称")),
    ),
    "travel": (
        ("destination", ("目的地",)),
        ("depart_time", ("出发时间",)),
        ("meeting_point", ("集合点", "集合地点")),
        ("train_no", ("车次",)),
    ),
}
LABELS: dict[NamedScenario, tuple[str, str]] = {
    "reading": ("阅读进度", "本次目标"),
    "meeting": ("开始时间", "地点"),
    "course": ("截止时间", "作业"),
    "travel": ("出发时间", "集合点"),
}
NO_PROGRESS = re.compile(
    r"纯文字|(?:不用|不要|不加|不做|无需|不需要|不显示|不使用)[^，。；;\n]{0,12}进度条"
)
DEFAULT_SMALL_TARGET = DisplayTargets(
    sizes=("2x2",),
    profiles=(
        TargetDisplayProfile(
            profile_id="oh20-2x2-minimum",
            revision=1,
            runtime_os="OpenHarmony",
            api_version=20,
            host="Previewer",
            size="2x2",
            width_vp=132.0,
            height_vp=132.0,
            provenance="sdk_previewer",
            evidence="docs/development/focus-2x2-report.md",
        ),
    ),
    data_case_ids=("normal",),
)


@dataclass
class Presentation:
    layout: LayoutSpec
    modes: dict[Size, Mode] = field(default_factory=dict)
    reading_progress_field: str | None = None

    @property
    def reading_progress_sizes(self) -> tuple[Size, ...]:
        return tuple(size for size, mode in self.modes.items() if mode.endswith("_progress"))

    @property
    def paired_reading(self) -> bool:
        return self.modes.get("4x4") in ("paired", "paired_progress")


def _fields(card: CardSpec) -> tuple[tuple[str, ...], Scenario] | None:
    for scenario, recipe in RECIPES.items():
        matched = []
        for key, labels in recipe:
            candidates = [
                f.id for f in card.data.fields if f.id == key or f.label.strip() in labels
            ]
            if len(candidates) != 1 or not str(card.data.sample[candidates[0]]).strip():
                break
            matched.append(candidates[0])
        if len(matched) == len(recipe) and len(set(matched)) == len(recipe):
            return tuple(matched), scenario
    fields = {field.id: field for field in card.data.fields}
    if len(fields) != 3 or len(card.information) != 3 or card.actions:
        return None
    sizes = set(card.sizes)
    if any(
        item.kind != "text" or len(item.field_ids) != 1 or not sizes <= set(item.required_in)
        for item in card.information
    ):
        return None
    if {item.field_ids[0] for item in card.information} != fields.keys():
        return None
    if any(
        field.type != "string"
        or not isinstance(value := card.data.sample.get(field.id), str)
        or not value.strip()
        for field in fields.values()
    ):
        return None
    by_priority = sorted(
        card.information, key=lambda item: ("primary", "secondary", "tertiary").index(item.priority)
    )
    focus, main, detail = by_priority
    if focus.priority != "primary" or main.priority == "primary":
        return None
    return (main.field_ids[0], focus.field_ids[0], detail.field_ids[0]), "generic"


def _parts(
    variant: Variant, title: str, fields: tuple[str, ...], missing_heading: str | None
) -> tuple[Column, Text, dict[str, Text]] | None:
    root = variant.root
    if (
        not isinstance(root, Column)
        or root.style
        or root.action_id
        or len(root.children) not in (len(fields), len(fields) + 1)
    ):
        return None
    headings: list[Text] = []
    bound: dict[str, Text] = {}
    for node in root.children:
        if not isinstance(node, Text) or node.action_id:
            return None
        if isinstance(node.value, FieldText):
            bound[node.value.field] = node
        elif node.value.literal == title:
            headings.append(node)
        else:
            return None
    if set(bound) != set(fields):
        return None
    if len(headings) == 1:
        heading = headings[0]
    elif missing_heading is not None and len(root.children) == len(fields):
        heading = _caption(f"visual_heading_{variant.size}", missing_heading)
    else:
        return None
    return root, heading, bound


def _caption(node_id: str, value: str) -> Text:
    return Text(
        id=node_id,
        type="text",
        value=LiteralText(literal=value),
        max_lines=1,
        overflow="wrap",
        style=NodeStyle(role="caption", color="secondary_text"),
    )


def _style(
    variant: Variant,
    parts: tuple[Column, Text, Text, Text, Text],
    scenario: Scenario,
    role: Role,
    labels: tuple[str, str],
) -> None:
    root, heading, main, focus, detail = parts
    focus_label, detail_label = labels
    if variant.size == "4x4":
        group_label_value_sections(
            root,
            heading,
            main,
            focus,
            detail,
            focus_label=focus_label,
            detail_label=detail_label,
        )
        return
    for node in (heading, main, focus, detail):
        node.max_lines = 1
    focus.style = NodeStyle(role=role, color="accent")
    if variant.size == "2x2":
        heading.style = NodeStyle(role="title", color="secondary_text")
        main.style = NodeStyle(role="body")
        detail.style = NodeStyle(role="caption", color="secondary_text")
        if scenario == "course":
            main.style, detail.style = detail.style, main.style
            root.children = [heading, focus, detail, main]
        else:
            root.children = [heading, focus, main, detail]
        root.gap, variant.padding = "md", "sm"
        if scenario == "generic":
            root.children.insert(1, _caption("visual_2x2_focus_label", focus_label))
            root.gap = "sm"
        return
    heading.style = NodeStyle(role="caption", color="secondary_text")
    main.style = NodeStyle(role="title")
    detail.style = NodeStyle(role="body")
    left: list[Node] = [heading, main]
    right: list[Node] = [_caption("visual_2x4_focus_label", focus_label), focus]
    details = [_caption("visual_2x4_detail_label", detail_label), detail]
    if scenario == "course":
        left.extend(details)
    else:
        right.extend(details)
    variant.padding = "md"
    variant.root = Row(
        id=root.id,
        type="row",
        gap="lg",
        children=[
            Column(
                id="visual_2x4_left",
                type="column",
                gap="sm" if scenario in ("course", "travel") else "md",
                children=left,
            ),
            Column(
                id="visual_2x4_right",
                type="column",
                gap="sm",
                children=right,
            ),
        ],
    )


def select_presentation(
    card: CardSpec, baseline: LayoutSpec, targets: DisplayTargets | None, description: str
) -> Presentation:
    selection = Presentation(baseline)
    semantic_fields = _fields(card)
    if semantic_fields is None or check_layout_coverage(baseline, card):
        return selection
    fields, scenario = semantic_fields
    main_field, focus_field, detail_field, *extra_fields = fields
    missing_heading = None
    if scenario == "generic":
        field_labels = {field.id: field.label.strip() for field in card.data.fields}
        labels_by_field = {
            item.field_ids[0]: item.label.strip() or field_labels[item.field_ids[0]]
            for item in card.information
        }
        labels = labels_by_field[focus_field], labels_by_field[detail_field]
        if not all(labels):
            return selection
        missing_heading = card.title
    else:
        labels = LABELS[scenario]
    if scenario == "travel":
        missing_heading = card.title
    if scenario == "course":
        course_name = str(card.data.sample[fields[0]]).strip()
        missing_heading = card.title
        if card.title not in description and card.title in (
            f"{course_name}作业",
            f"{course_name}课程作业",
        ):
            missing_heading = "课程作业"
    progress_field = (
        fields[1]
        if (
            scenario == "reading"
            and page_ratio(card.data.sample[fields[1]])
            and not NO_PROGRESS.search(description)
            and not NO_PROGRESS.search(card.intent)
        )
        else None
    )
    targets = targets or DEFAULT_SMALL_TARGET
    for index, original in enumerate(baseline.variants):
        size = original.size
        if size == "2x2" and scenario == "travel":
            continue
        trials: list[tuple[Mode, Role, str | None]]
        if size == "2x2":
            trials = [("focus_hero", "hero", None), ("focus_title", "title", None)]
        elif size == "2x4":
            trials = [("two_zone", "hero", None)]
            if scenario == "generic":
                trials.append(("two_zone", "title", None))
            if progress_field:
                trials.insert(0, ("two_zone_progress", "hero", progress_field))
        else:
            trials = [("grouped", "hero", None)]
            if progress_field:
                trials[:0] = [
                    ("paired_progress", "hero", progress_field),
                    ("grouped_progress", "hero", progress_field),
                ]
            else:
                trials.insert(0, ("paired", "hero", None))
        for mode, role, bar in trials:
            candidate = selection.layout.model_copy(deep=True)
            variant = candidate.variants[index]
            parts = _parts(variant, card.title, fields, missing_heading)
            if parts is None:
                break
            root, heading, bound = parts
            focus = bound[focus_field]
            _style(
                variant,
                (root, heading, bound[main_field], focus, bound[detail_field]),
                scenario,
                role,
                labels,
            )
            if scenario == "travel":
                assert isinstance(variant.root, (Column, Row))
                header = variant.root.children[0]
                assert isinstance(header, Column)
                train = bound[extra_fields[0]]
                train.style = NodeStyle(role="body", color="secondary_text")
                header.children.append(train)
            if scenario != "reading" and mode == "paired":
                focus.style = NodeStyle(role="title", color="accent")
            if check_layout_coverage(candidate, card):
                break
            fit = propose_text_repair(
                card,
                candidate,
                targets,
                compact_focus=True,
                two_zone=True,
                only_size=size,
                preserve_all_text=True,
                reading_progress_field=bar,
                grouped_reading=size == "4x4",
                paired_reading=mode in ("paired", "paired_progress"),
            )
            if fit.issues or (
                size != "4x4" and focus.id not in _single_line_focus_ids(fit.layout.variants[index])
            ):
                continue
            selection.layout = fit.layout.model_copy(update={"revision": baseline.revision + 1})
            selection.modes[size] = mode
            if bar:
                selection.reading_progress_field = bar
            break
    return selection


def _single_line_focus_ids(variant: Variant) -> set[str]:
    root = variant.root
    if isinstance(root, Row):
        root = root.children[1]
    assert isinstance(root, Column)
    return {node.id for node in root.children if isinstance(node, Text) and node.max_lines == 1}
