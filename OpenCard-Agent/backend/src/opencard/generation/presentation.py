"""Select proven static card presentations after the layout role has finished."""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Literal

from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.base import Size
from opencard.contracts.display import DisplayTargets, TargetDisplayProfile
from opencard.contracts.layout import (
    Column,
    FieldText,
    Grid,
    LiteralText,
    Node,
    NodeStyle,
    Row,
    Text,
    Variant,
)
from opencard.validation import check_layout_coverage

from .comparison import comparison, comparison_fits, comparison_focus_field
from .entries import LABELS as ENTRY_LABELS
from .entries import PLAIN_TEXT, entry_list, entry_list_fits
from .metric import (
    PERIOD_LABEL,
    fold_metric_period,
    metric_balance_period,
    metric_field,
    redundant_balance_caption,
)
from .reading_arkts import ReadingFields, activity_progress_face, reading_face, reading_page_counts
from .reading_progress import group_label_value_sections
from .text_fallback import text_fallback
from .text_repair import propose_text_repair

Role = Literal["hero", "title"]
Mode = Literal[
    "metric",
    "text_fallback",
    "entry_list",
    "comparison",
    "focus_hero",
    "focus_title",
    "native_reading_progress",
    "native_activity_progress",
    "two_zone",
    "paired",
    "grouped",
]
NamedScenario = Literal["reading", "meeting", "course", "travel"]
Scenario = NamedScenario | Literal["generic"]
RECIPES: dict[NamedScenario, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "reading": (
        ("book_title", ("书名",)),
        ("reading_progress", ("阅读进度", "已读页数", "已读")),
        ("session_goal", ("本次目标", "阅读目标", "本次阅读目标", "今晚目标")),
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
    reading_design_fields: ReadingFields | None = None
    metric_fields: dict[Size, str] = field(default_factory=dict)

    @property
    def reading_progress_sizes(self) -> tuple[Size, ...]:
        return tuple(size for size, mode in self.modes.items() if mode == "native_reading_progress")

    @property
    def reading_design_sizes(self) -> tuple[Size, ...]:
        if self.reading_design_fields is None:
            return ()
        return tuple(
            size
            for size, mode in self.modes.items()
            if mode == "native_reading_progress" or (size == "2x2" and mode.startswith("focus_"))
        )

    @property
    def paired_reading(self) -> bool:
        return self.modes.get("4x4") == "paired"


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
            if scenario == "reading" and len(card.data.fields) == 4:
                totals = [
                    f.id for f in card.data.fields if f.label.strip() in ("总页数", "全书页数")
                ]
                if len(totals) == 1 and totals[0] not in matched:
                    matched.extend(totals)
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
        if scenario == "reading":
            heading.style = NodeStyle(role="caption", color="secondary_text")
            root.children = [heading, main, focus, detail]
        elif scenario == "course":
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


def _select_metric(
    card: CardSpec,
    baseline: LayoutSpec,
    targets: DisplayTargets,
    field_id: str,
    *,
    only_size: Size | None = None,
) -> Presentation:
    selection = Presentation(baseline)
    label = next(field.label for field in card.data.fields if field.id == field_id)
    value = card.data.sample.get(field_id)
    if label == "对照数值" and isinstance(value, str):
        period_label, separator, _ = value.partition(" · ")
        if separator and PERIOD_LABEL.fullmatch(period_label):
            label = period_label
    used_ids = {node.id for variant in baseline.variants for node in _walk(variant.root)}

    def unique_id(prefix: str) -> str:
        while prefix in used_ids:
            prefix += "_"
        used_ids.add(prefix)
        return prefix

    for index, original in enumerate(baseline.variants):
        if only_size is not None and original.size != only_size:
            continue
        root = original.root
        if (
            not isinstance(root, Column)
            or root.style
            or not all(isinstance(node, Text) for node in root.children)
        ):
            continue
        candidate = selection.layout.model_copy(deep=True)
        variant = candidate.variants[index]
        root = variant.root
        assert isinstance(root, Column)
        texts = [node for node in root.children if isinstance(node, Text)]
        focus_nodes = [
            node
            for node in texts
            if isinstance(node.value, FieldText) and node.value.field == field_id
        ]
        if len(focus_nodes) != 1:
            continue
        focus = focus_nodes[0]
        rest: list[Node] = [node for node in texts if node is not focus]
        heading = next(
            (
                node
                for node in rest
                if isinstance(node, Text)
                and isinstance(node.value, LiteralText)
                and node.value.literal.endswith(card.title)
            ),
            None,
        )
        if heading is not None:
            rest.remove(heading)
        heading = heading or _caption(unique_id(f"metric_heading_{variant.size}"), card.title)
        heading.style = NodeStyle(role="caption", color="secondary_text")
        focus.style = NodeStyle(role="hero", color="accent")
        focus.max_lines = 1
        focus.overflow = "wrap"
        display_title = heading.value.literal if isinstance(heading.value, LiteralText) else ""
        period = metric_balance_period(display_title, label)
        if period:
            if period not in display_title:
                heading.value = LiteralText(literal=period + display_title)
            rest = [
                node
                for node in rest
                if not isinstance(node, Text) or not redundant_balance_caption(node, period)
            ]
        lead: list[Node] = [heading]
        if not period and label not in card.title:
            existing = next(
                (
                    node
                    for node in rest
                    if isinstance(node, Text)
                    and isinstance(node.value, LiteralText)
                    and node.value.literal == label
                    and node.information_id is None
                    and node.action_id is None
                ),
                None,
            )
            if existing:
                rest.remove(existing)
                lead.append(existing)
            else:
                lead.append(_caption(unique_id(f"metric_label_{variant.size}"), label))
        lead.append(focus)
        root.gap = "md"
        variant.padding = "lg" if variant.size == "4x4" else "md"
        root.children = lead + rest
        if variant.size == "4x4":
            fold_metric_period(root, field_id)
        if check_layout_coverage(candidate, card):
            continue
        if variant.size == "2x4" and any(
            isinstance(node, Text) and isinstance(node.value, FieldText) for node in rest
        ):
            variant.root = Row(
                id=root.id,
                type="row",
                gap="lg",
                children=[
                    Column(id=unique_id("metric_left"), type="column", gap="sm", children=lead),
                    Column(id=unique_id("metric_right"), type="column", gap="sm", children=rest),
                ],
            )
        fit = propose_text_repair(
            card,
            candidate,
            targets,
            only_size=variant.size,
            two_zone=True,
            preserve_all_text=True,
            metric_field=field_id,
        )
        if fit.issues and isinstance(variant.root, Row):
            variant.root = root
            fit = propose_text_repair(
                card,
                candidate,
                targets,
                only_size=variant.size,
                preserve_all_text=True,
                metric_field=field_id,
            )
        if fit.issues:
            continue
        selection.layout = fit.layout.model_copy(update={"revision": baseline.revision + 1})
        selection.metric_fields[variant.size] = field_id
        selection.modes[variant.size] = "metric"
    return selection


def _walk(node: Node) -> Iterator[Node]:
    yield node
    if isinstance(node, (Column, Grid, Row)):
        for child in node.children:
            yield from _walk(child)


def select_presentation(
    card: CardSpec, baseline: LayoutSpec, targets: DisplayTargets | None, description: str
) -> Presentation:
    selection = Presentation(baseline)
    if not card.actions and not check_layout_coverage(baseline, card):
        explicit_text = PLAIN_TEXT.search(description + "\n" + card.intent)
        if not explicit_text:
            display_targets = targets or DEFAULT_SMALL_TARGET
            selection.modes = {
                variant.size: "comparison"
                for variant in baseline.variants
                if (comparison_plan := comparison(card, variant))
                and comparison_fits(comparison_plan, variant.size, display_targets)
            }
            if selection.modes:
                small = next((v for v in baseline.variants if v.size == "2x2"), None)
                if small is not None and "2x2" not in selection.modes:
                    for variant in baseline.variants:
                        if variant.size not in selection.modes:
                            continue
                        selected_comparison = comparison(card, variant)
                        if selected_comparison and (
                            field_id := comparison_focus_field(card, small, selected_comparison)
                        ):
                            compact = _select_metric(
                                card, baseline, display_targets, field_id, only_size="2x2"
                            )
                            selection.layout = compact.layout
                            selection.metric_fields.update(compact.metric_fields)
                            selection.modes.update(compact.modes)
                            break
                return selection
            selection.modes = {
                variant.size: "entry_list"
                for variant in baseline.variants
                if (plan := entry_list(card, variant))
                and entry_list_fits(plan, variant.size, display_targets)
            }
            if selection.modes or any(field.label in ENTRY_LABELS for field in card.data.fields):
                for variant in baseline.variants:
                    if variant.size not in selection.modes and text_fallback(
                        card, variant, display_targets
                    ):
                        selection.modes[variant.size] = "text_fallback"
                if selection.modes:
                    return selection
            if not NO_PROGRESS.search(description + "\n" + card.intent):
                selection.modes = {
                    variant.size: "native_activity_progress"
                    for variant in baseline.variants
                    if activity_progress_face(card, variant, display_targets)
                }
                if selection.modes:
                    return selection
        if explicit_text:
            selection.modes = {
                variant.size: "text_fallback"
                for variant in baseline.variants
                if text_fallback(card, variant, targets or DEFAULT_SMALL_TARGET)
            }
            if selection.modes:
                return selection
        if field_id := metric_field(card):
            if explicit_text:
                return selection
            return _select_metric(card, baseline, targets or DEFAULT_SMALL_TARGET, field_id)
    semantic_fields = _fields(card)
    if semantic_fields is None or check_layout_coverage(baseline, card):
        return selection
    fields, scenario = semantic_fields
    main_field, focus_field, detail_field, *extra_fields = fields
    split_reading = scenario == "reading" and bool(extra_fields)
    if split_reading and (
        card.actions
        or not any(
            field.id == focus_field and field.label.strip() in ("已读", "已读页数")
            for field in card.data.fields
        )
    ):
        return selection
    missing_heading = card.title if split_reading else None
    if scenario == "generic":
        field_labels = {field.id: field.label.strip() for field in card.data.fields}
        labels_by_field = {}
        for item in card.information:
            field_id = item.field_ids[0]
            label = item.label.strip()
            field_label = field_labels[field_id]
            value = str(card.data.sample[field_id]).strip()
            prefix = label.removesuffix(value).rstrip(" :：")
            # Keep qualifiers unless the field name already expresses them.
            repeats_value = label.endswith(value) and field_label.startswith(prefix)
            if not label or (field_label and repeats_value):
                label = field_label
            labels_by_field[field_id] = label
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
    plain_text = bool(
        re.search(r"纯文[字本]|只(?:用|要|显示)文字", description + "\n" + card.intent)
    )
    omit_icons = plain_text or bool(re.search(r"不(?:要|用|显示)图标", description))
    if (
        scenario == "reading"
        and not plain_text
        and not NO_PROGRESS.search(description + "\n" + card.intent)
    ):
        design_fields: ReadingFields = (main_field, focus_field, detail_field)
        if split_reading:
            design_fields = (main_field, focus_field, detail_field, extra_fields[0])
        if reading_page_counts(card, design_fields):
            selection.reading_design_fields = design_fields
    targets = targets or DEFAULT_SMALL_TARGET
    shared_value_title_card = (
        scenario == "generic"
        and card.data.sample[main_field] == card.title
        and card.data.sample[focus_field] == card.data.sample[detail_field]
    )
    for index, original in enumerate(baseline.variants):
        size = original.size
        if shared_value_title_card and text_fallback(card, original, targets):
            selection.modes[size] = "text_fallback"
            continue
        reading_fields = selection.reading_design_fields
        if (
            size != "2x2"
            and reading_fields is not None
            and _parts(original, card.title, fields, missing_heading) is not None
            and reading_face(card, size, targets, reading_fields) is not None
        ):
            selection.modes[size] = "native_reading_progress"
            selection.reading_progress_field = reading_fields[1]
            continue
        if split_reading:
            continue
        if size == "2x2" and scenario == "travel":
            continue
        trials: list[tuple[Mode, Role]]
        if size == "2x2":
            trials = [("focus_hero", "hero"), ("focus_title", "title")]
        elif size == "2x4":
            trials = [("two_zone", "hero")]
            if scenario == "generic":
                trials.append(("two_zone", "title"))
        else:
            trials = [("grouped", "hero")]
            if not omit_icons:
                trials.insert(0, ("paired", "hero"))
        for mode, role in trials:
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
                grouped_reading=size == "4x4",
                paired_reading=mode == "paired",
            )
            if fit.issues or (
                size != "4x4" and focus.id not in _single_line_focus_ids(fit.layout.variants[index])
            ):
                continue
            selection.layout = fit.layout.model_copy(update={"revision": baseline.revision + 1})
            selection.modes[size] = mode
            break
    if scenario == "generic":
        for variant in selection.layout.variants:
            if variant.size not in selection.modes and text_fallback(card, variant, targets):
                selection.modes[variant.size] = "text_fallback"
    return selection


def _single_line_focus_ids(variant: Variant) -> set[str]:
    root = variant.root
    if isinstance(root, Row):
        root = root.children[1]
    assert isinstance(root, Column)
    return {node.id for node in root.children if isinstance(node, Text) and node.max_lines == 1}
