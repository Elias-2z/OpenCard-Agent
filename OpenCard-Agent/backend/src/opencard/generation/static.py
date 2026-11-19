"""Deterministic static multi-size cards, column/text, string snapshots."""

import hashlib
import json
import re
import shutil
import tempfile
from collections.abc import Collection
from pathlib import Path

from opencard.contracts import CardSpec, LayoutSpec, parse_contract
from opencard.contracts.artifacts import SourceFile, SourceManifest
from opencard.contracts.base import Size
from opencard.contracts.diagnostics import ContractDiagnostic
from opencard.contracts.internal import PortError, WorkspaceSnapshot
from opencard.contracts.layout import Column, FieldText, Node, Row, Text
from opencard.validation import check_layout_coverage

from .reading_progress import (
    PAIR_COLUMN_GAP,
    PAIR_CONTENT_GAP,
    PAIR_HEIGHT,
    PAIR_HORIZONTAL_MARGIN,
    PAIR_PADDING,
    PAIR_TOP_PADDING,
    PAIR_VALUE_FONTS,
    PANEL_COLORS,
    PANEL_PADDING,
    TRACK_HEIGHT,
    paired_value_lines,
    reading_ratio,
    reading_sections,
)
from .two_zone import two_zone_columns
from .typography import EMPTY_GAP, empty_data, font_size, root_alignment
from .typography import GAPS as GAPS
from .typography import PADDING as PADDING

UI = "entry/src/main/ets/widget/pages/WidgetCard.ets"
COLORS = {
    "warm_light": ["#FFF8F0", "#2D241E", "#6D5E52"],
    "cool_light": ["#F3F7FF", "#18253B", "#52627A"],
    "neutral_light": ["#FFFFFF", "#172033", "#586174"],
    "neutral_dark": ["#18202C", "#F5F7FA", "#B2BDCC"],
}


def _json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def _safe(root: Path, name: str) -> Path:
    parts = name.split("/")
    if not name or any(p in ("", ".", "..") for p in parts) or "\\" in name or ":" in name:
        raise PortError("UNSAFE_PATH", "Unsafe source path")
    target = root.joinpath(*parts)
    for item in [target, *target.parents]:
        if item == root:
            break
        if item.is_symlink():
            raise PortError("UNSAFE_PATH", "Symlinked source path")
    if not target.resolve().is_relative_to(root):
        raise PortError("UNSAFE_PATH", "Source escapes root")
    return target


def verify_snapshot(snapshot: WorkspaceSnapshot) -> None:
    if snapshot.path.is_symlink():
        raise PortError("UNSAFE_PATH", "Symlinked snapshot root")
    root = snapshot.path.resolve()
    ignored: list[tuple[str, ...]] = [
        (name,) for name in ("build", ".hvigor", ".preview", ".idea", "oh_modules", "node_modules")
    ]
    ignored += [
        ("entry", name) for name in ("build", ".hvigor", ".preview", "oh_modules", "node_modules")
    ]
    entries = [
        p
        for p in root.rglob("*")
        if not any(p.relative_to(root).parts[: len(prefix)] == prefix for prefix in ignored)
        and p.relative_to(root).as_posix() != "local.properties"
    ]
    if any(p.is_symlink() for p in entries):
        raise PortError("UNSAFE_PATH", "Symlink in source snapshot")
    expected = {f.path for f in snapshot.manifest.files}
    if len(expected) != len(snapshot.manifest.files):
        raise PortError("DUPLICATE_SOURCE_PATH", "Duplicate source manifest path")
    actual = {p.relative_to(root).as_posix() for p in entries if p.is_file()}
    if actual != expected:
        raise PortError("SOURCE_SET_MISMATCH", "Snapshot file set changed")
    for file in snapshot.manifest.files:
        path = _safe(root, file.path)
        data = path.read_bytes()
        if len(data) != file.bytes or hashlib.sha256(data).hexdigest() != file.sha256:
            raise PortError("SOURCE_HASH_MISMATCH", "Snapshot source changed")


def validate_static_card(card: CardSpec) -> None:
    """Implemented emitter subset, not a full natural-language requirements validator."""
    if not card.sizes or len(set(card.sizes)) != len(card.sizes):
        raise PortError(
            "INVALID_LAYOUT",
            "Requested sizes must be nonempty and unique",
            diagnostics=(ContractDiagnostic("UNIQUE_SIZES", "/sizes"),),
        )
    if (
        card.actions
        or card.data.derived
        or card.data.assets
        or any(a.requires_confirmation for a in card.assumptions)
    ):
        raise PortError(
            "UNSUPPORTED_CAPABILITY",
            "Unsupported action/data or unresolved assumption",
            diagnostics=tuple(
                ContractDiagnostic("STATIC_CARD_ONLY", location)
                for location, present in (
                    ("/actions", bool(card.actions)),
                    ("/data/derived", bool(card.data.derived)),
                    ("/data/assets", bool(card.data.assets)),
                    *(
                        (f"/assumptions/{i}/requiresConfirmation", assumption.requires_confirmation)
                        for i, assumption in enumerate(card.assumptions)
                    ),
                )
                if present
            ),
        )
    if card.data.source.mode not in ("sample", "inline") or card.data.source.refresh != "none":
        raise PortError(
            "UNSUPPORTED_CAPABILITY",
            "Only static snapshot data is supported",
            diagnostics=(ContractDiagnostic("STATIC_SOURCE", "/data/source"),),
        )
    ids = [f.id for f in card.data.fields]
    if len(set(ids)) != len(ids) or set(ids) != set(card.data.sample):
        raise PortError(
            "DATA_TYPE_MISMATCH",
            "Fields and snapshot values must match exactly",
            diagnostics=(ContractDiagnostic("FIELD_SAMPLE_SET", "/data"),),
        )
    if any(f.type != "string" or f.nullable for f in card.data.fields) or any(
        not isinstance(v, str) for v in card.data.sample.values()
    ):
        raise PortError(
            "UNSUPPORTED_CAPABILITY",
            "Only non-null string fields are supported",
            diagnostics=(ContractDiagnostic("NON_NULL_STRING_DATA", "/data"),),
        )
    for entries in (card.information, card.acceptance, card.actions):
        names = [x.id for x in entries]
        if len(names) != len(set(names)):
            raise PortError(
                "DUPLICATE_ID",
                "Duplicate specification ID",
                diagnostics=(ContractDiagnostic("UNIQUE_SPEC_IDS"),),
            )
    if any(i.kind != "text" or not set(i.required_in) <= set(card.sizes) for i in card.information):
        raise PortError(
            "UNSUPPORTED_CAPABILITY",
            "Only text information is supported",
            diagnostics=(ContractDiagnostic("TEXT_INFORMATION", "/information"),),
        )


def _validate(card: CardSpec, layout: LayoutSpec, *, two_zone: bool = False) -> None:
    validate_static_card(card)
    if card.card_id != layout.card_id or card.style.theme != layout.theme:
        raise PortError("SPEC_MISMATCH", "Card identity/theme differs from layout")
    if {v.size for v in layout.variants} != set(card.sizes):
        raise PortError("INVALID_LAYOUT", "Layout sizes must equal requested sizes")
    if check_layout_coverage(layout, card):
        raise PortError("INVALID_LAYOUT", "Layout does not satisfy information coverage")
    nodes: set[str] = set()
    covered: set[str] = set()
    variant_count = 0

    def visit(node: Node, depth: int) -> None:
        nonlocal variant_count
        if depth > 6 or variant_count >= 64 or node.id in nodes:
            raise PortError("INVALID_LAYOUT", "Node identity or layout limits violated")
        nodes.add(node.id)
        variant_count += 1
        if node.action_id:
            raise PortError("UNSUPPORTED_CAPABILITY", "Node actions are unsupported")
        if isinstance(node, Column):
            if node.style and (node.style.role or node.style.color):
                raise PortError("INVALID_LAYOUT", "Container cannot have text styling")
            for child in node.children:
                visit(child, depth + 1)
        elif isinstance(node, Row) and depth == 1:
            for child in node.children:
                visit(child, depth + 1)
        elif isinstance(node, Text):
            if node.information_id:
                covered.add(node.information_id)
            if isinstance(node.value, FieldText) and node.value.format != "plain":
                raise PortError(
                    "UNSUPPORTED_CAPABILITY", "Only plain string formatting is supported"
                )
        else:
            raise PortError("UNSUPPORTED_CAPABILITY", "Only column/text nodes are implemented")

    for variant in layout.variants:
        variant_count = 0
        if not isinstance(variant.root, Column) and not (
            two_zone
            and variant.size == "2x4"
            and isinstance(variant.root, Row)
            and two_zone_columns(variant.root) is not None
        ):
            raise PortError("UNSUPPORTED_CAPABILITY", "Unsupported root layout")
        visit(variant.root, 1)
    for rule in card.acceptance:
        if rule.required and not (
            (rule.check == "field_present" and rule.target_id in covered)
            or (rule.check == "size_covered" and rule.target_id in card.sizes)
        ):
            raise PortError("UNSUPPORTED_ACCEPTANCE", "Required acceptance rule cannot be verified")


def _emit(
    node: Node,
    card: CardSpec,
    size: Size,
    level: int,
    *,
    compact_focus: bool,
    weighted: bool = False,
    reading_progress_field: str | None = None,
    grouped_reading: bool = False,
    reading_panel: bool = False,
    paired_reading: bool = False,
    value_line: tuple[str, int, bool] | None = None,
    keep_text_ending_together: bool = False,
) -> list[str]:
    indent = "  " * level
    if isinstance(node, Row):
        lines = [indent + f"Row({{ space: {GAPS[node.gap]} }}) {{"]
        for child in node.children:
            lines.extend(
                _emit(
                    child,
                    card,
                    size,
                    level + 1,
                    compact_focus=compact_focus,
                    weighted=True,
                    reading_progress_field=reading_progress_field if size == "2x4" else None,
                )
            )
        return lines + [
            indent + "}",
            indent + ".width('100%')",
            indent + ".alignItems(VerticalAlign.Center)",
        ]
    if isinstance(node, Column):
        lines = [indent + f"Column({{ space: {GAPS[node.gap]} }}) {{"]
        for index, child in enumerate(node.children):
            panel = grouped_reading and index == 1
            display = (
                paired_value_lines(card, node, child, reading_progress_field)
                if paired_reading and isinstance(child, Text)
                else ()
            )
            for value_line_override in display or (None,):
                render_node = (
                    child.model_copy(update={"max_lines": 1}) if len(display) > 1 else child
                )
                lines.extend(
                    _emit(
                        render_node,
                        card,
                        size,
                        level + 1,
                        compact_focus=compact_focus,
                        reading_progress_field=reading_progress_field if panel else None,
                        reading_panel=panel,
                        paired_reading=paired_reading,
                        value_line=value_line_override,
                        keep_text_ending_together=(
                            weighted
                            or keep_text_ending_together
                            or (grouped_reading and index == 2)
                        ),
                    )
                )
            if reading_progress_field and isinstance(child, Text):
                ratio = reading_ratio(card, child, reading_progress_field)
                if ratio:
                    current, total = ratio
                    inner = indent + "  "
                    lines += [
                        inner + f"Progress({{ value: {current}, total: {total}, "
                        "type: ProgressType.Linear })",
                        inner + ".width('100%')",
                        inner + f".height({TRACK_HEIGHT})",
                        inner + f".style({{ strokeWidth: {TRACK_HEIGHT} }})",
                        inner + ".color($r('app.color.card_accent'))",
                    ]
        align = (node.style.align if node.style and node.style.align else "start").title()
        lines += [
            indent + "}",
            indent + f".alignItems(HorizontalAlign.{align})",
            indent + (".layoutWeight(1)" if weighted else ".width('100%')"),
        ]
        if reading_panel:
            lines += [
                indent + f".padding({PANEL_PADDING})",
                indent + ".borderRadius(18)",
                indent + f".backgroundColor('{PANEL_COLORS[card.style.theme]}')",
            ]
        return lines
    assert isinstance(node, Text)
    value = (
        card.data.sample[node.value.field]
        if isinstance(node.value, FieldText)
        else node.value.literal
    )
    role = node.style.role if node.style and node.style.role else "body"
    font = font_size(size, role, compact_focus=compact_focus)
    if paired_reading:
        font = PAIR_VALUE_FONTS.get(role, font)
    bold = role in ("title", "hero")
    if value_line is not None:
        value, font, bold = value_line
    if (
        keep_text_ending_together
        and node.overflow == "wrap"
        and node.max_lines == 2
        and isinstance(value, str)
        and re.fullmatch(r"[\u4e00-\u9fff]{5,}", value)
    ):
        # The word joiner keeps the last two Han characters together without a forced newline.
        value = value[:-1] + "\u2060" + value[-1]
    color = node.style.color if node.style and node.style.color else "primary_text"
    resource = {
        "primary_text": "card_title",
        "secondary_text": "card_secondary",
        "accent": "card_accent",
    }[color]
    align = (node.style.align if node.style and node.style.align else "start").title()
    lines = [
        indent + "Text(" + json.dumps(value, ensure_ascii=True) + ")",
        indent + f".fontSize({font})",
    ]
    lines += [
        indent + f".fontColor($r('app.color.{resource}'))",
        indent + f".textAlign(TextAlign.{align})",
        indent + f".maxLines({node.max_lines})",
        indent + ".width('100%')",
    ]
    if bold:
        lines.append(indent + ".fontWeight(FontWeight.Bold)")
    if node.overflow == "ellipsis":
        lines.append(indent + ".textOverflow({ overflow: TextOverflow.Ellipsis })")
    return lines


def _emit_label_value_panel(
    section: Column,
    card: CardSpec,
    level: int,
    *,
    highlighted: bool,
    progress_field: str | None = None,
) -> list[str]:
    indent = "  " * level
    surface = PANEL_COLORS[card.style.theme]
    return _emit(
        section.model_copy(update={"gap": PAIR_CONTENT_GAP}),
        card,
        "4x4",
        level,
        compact_focus=False,
        weighted=True,
        reading_progress_field=progress_field,
        paired_reading=True,
    ) + [
        indent + ".height('100%')",
        indent + f".padding({{ top: {PAIR_TOP_PADDING}, bottom: {PAIR_PADDING}, "
        f"left: {PAIR_PADDING}, right: {PAIR_PADDING} }})",
        indent + ".borderRadius(18)",
        indent
        + (
            f".backgroundColor('{surface}')"
            if highlighted
            else f".border({{ width: 1, color: '{surface}' }})"
        ),
    ]


def _emit_reading_pair(
    root: Column, card: CardSpec, level: int, progress_field: str | None
) -> list[str]:
    sections = reading_sections(root)
    assert sections is not None
    heading, progress, goal = sections
    indent = "  " * level
    inner = indent + "  "
    gap = GAPS[root.gap]
    lines = [indent + f"Column({{ space: {gap} }}) {{"]
    lines += _emit(heading, card, "4x4", level + 1, compact_focus=False)
    lines.append(inner + f"Row({{ space: {GAPS[PAIR_COLUMN_GAP]} }}) {{")
    lines += _emit_label_value_panel(
        progress, card, level + 2, highlighted=True, progress_field=progress_field
    )
    lines += _emit_label_value_panel(goal, card, level + 2, highlighted=False)
    lines += [
        inner + "}",
        inner + ".width('100%')",
        inner + f".height({PAIR_HEIGHT})",
        indent + "}",
        indent + ".width('100%')",
    ]
    return lines


def generate_project(
    card_path: Path,
    layout_path: Path,
    template: Path,
    template_manifest_path: Path,
    output: Path,
    *,
    compact_focus: bool = False,
    compact_focus_sizes: Collection[Size] = (),
    two_zone: bool = False,
    reading_progress_field: str | None = None,
    reading_progress_sizes: Collection[Size] = ("2x4", "4x4"),
    grouped_reading: bool = False,
    paired_reading: bool = False,
) -> WorkspaceSnapshot:
    raw_card = card_path.read_bytes()
    card = parse_contract("card-spec", raw_card)
    layout = parse_contract("layout-spec", layout_path.read_bytes())
    manifest = parse_contract("source-manifest", template_manifest_path.read_bytes())
    assert isinstance(card, CardSpec) and isinstance(layout, LayoutSpec)
    assert isinstance(manifest, SourceManifest)
    if (
        layout.card_spec_ref.kind != "card_spec"
        or layout.card_spec_ref.revision != card.revision
        or layout.card_spec_ref.sha256 != hashlib.sha256(raw_card).hexdigest()
    ):
        raise PortError("SPEC_REFERENCE_MISMATCH", "Layout references a different CardSpec")
    _validate(card, layout, two_zone=two_zone)
    template = template.resolve()
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise PortError("OUTPUT_EXISTS", "Output must be a new directory")
    output = output.resolve()
    if output.resolve().is_relative_to(template) or template.is_relative_to(output.resolve()):
        raise PortError("UNSAFE_PATH", "Output must be separate from template")
    files: dict[str, bytes] = {}
    for file in manifest.files:
        data = _safe(template, file.path).read_bytes()
        if (
            file.path in files
            or hashlib.sha256(data).hexdigest() != file.sha256
            or len(data) != file.bytes
        ):
            raise PortError("TEMPLATE_HASH_MISMATCH", "Template differs from trusted manifest")
        files[file.path] = data
    if UI not in files:
        raise PortError("INVALID_TEMPLATE", "Template has no service card UI")
    multi = len(layout.variants) > 1
    dimension = {"2x2": 2, "2x4": 3, "4x4": 4}
    lines = ["let storage = new LocalStorage();", "@Entry(storage)"] if multi else ["@Entry"]
    lines += ["@Component", "struct WidgetCard {"]
    if multi:
        default_dimension = dimension[card.sizes[0]]
        lines += [f"  @LocalStorageProp('dimension') dimension: number = {default_dimension};"]
    lines += ["  build() {"]
    for index, variant in enumerate(layout.variants):
        progress_field = reading_progress_field if variant.size in reading_progress_sizes else None
        grouped = (
            grouped_reading
            and variant.size == "4x4"
            and isinstance(variant.root, Column)
            and reading_sections(variant.root) is not None
            and not empty_data(card.data.sample)
        )
        if multi:
            if index == len(layout.variants) - 1:
                lines += ["    } else {"]
            else:
                prefix = "    if" if index == 0 else "    } else if"
                lines += [f"{prefix} (this.dimension === {dimension[variant.size]}) {{"]
        level = 3 if multi else 2
        indent = "  " * level
        if empty_data(card.data.sample):
            # A wholly empty string snapshot is a defined business empty state.
            lines += [indent + f"Column({{ space: {EMPTY_GAP} }}) {{"]
            for text, font in (
                (card.title, font_size(variant.size, "title")),
                (variant.empty_state, font_size(variant.size, "body")),
            ):
                lines += [
                    indent + "  Text(" + json.dumps(text, ensure_ascii=True) + ")",
                    indent + f"    .fontSize({font})",
                    indent + "    .fontColor($r('app.color.card_title'))",
                    indent + "    .width('100%')",
                ]
            lines += [indent + "}", indent + ".width('100%')"]
        elif grouped and paired_reading and isinstance(variant.root, Column):
            lines += _emit_reading_pair(variant.root, card, level, progress_field)
        else:
            lines += _emit(
                variant.root,
                card,
                variant.size,
                level,
                compact_focus=compact_focus or variant.size in compact_focus_sizes,
                reading_progress_field=(
                    progress_field if grouped or isinstance(variant.root, Row) else None
                ),
                grouped_reading=grouped,
            )
        paired = grouped and paired_reading
        padding = PADDING[variant.padding]
        insets = (
            f"{{ top: {padding}, bottom: {padding}, left: {PAIR_HORIZONTAL_MARGIN}, "
            f"right: {PAIR_HORIZONTAL_MARGIN} }}"
            if paired
            else str(padding)
        )
        alignment = "Center" if paired else root_alignment(variant.size)
        lines += [
            indent + ".height('100%')",
            indent + f".justifyContent(FlexAlign.{alignment})",
            indent + f".padding({insets})",
            indent + ".backgroundColor($r('app.color.card_background'))",
        ]
    if multi:
        lines += ["    }"]
        ability = "entry/src/main/ets/entryformability/EntryFormAbility.ets"
        old = "return formBindingData.createFormBindingData('');"
        new = (
            "const dimension = _want.parameters?.[formInfo.FormParam.DIMENSION_KEY] as number;\n"
            f"    return formBindingData.createFormBindingData({{ dimension: dimension ?? "
            f"{dimension[card.sizes[0]]} }});"
        )
        if files[ability].decode().count(old) != 1:
            raise PortError("INVALID_TEMPLATE", "Missing dimension binding anchor")
        files[ability] = files[ability].decode().replace(old, new).encode()
    lines += ["  }", "}", ""]
    files[UI] = "\n".join(lines).encode()
    index_path = "entry/src/main/ets/pages/Index.ets"
    original_hint = "Text('请从桌面的服务卡片列表添加“今日任务”卡片。')"
    new_hint = (
        "Text("
        + json.dumps("请从桌面的服务卡片列表添加“" + card.title + "”卡片。", ensure_ascii=True)
        + ")"
    )
    files[index_path] = files[index_path].decode().replace(original_hint, new_hint).encode()

    background, primary, secondary = COLORS[card.style.theme]
    colors = {
        "color": [
            {"name": k, "value": v}
            for k, v in (
                ("start_window_background", background),
                ("card_background", background),
                ("card_title", primary),
                ("card_secondary", secondary),
                ("card_accent", card.style.accent),
            )
        ]
    }
    for mode in ("base", "dark"):
        files[f"entry/src/main/resources/{mode}/element/color.json"] = _json(colors)
    scope = json.loads(files["AppScope/app.json5"])
    scope["app"]["bundleName"] = "org.opencard.generated." + re.sub("[^a-z0-9]", "", card.card_id)
    files["AppScope/app.json5"] = _json(scope)
    app_strings = json.loads(files["AppScope/resources/base/element/string.json"])
    for entry in app_strings["string"]:
        if entry["name"] == "app_name":
            entry["value"] = card.title
    files["AppScope/resources/base/element/string.json"] = _json(app_strings)
    strings = json.loads(files["entry/src/main/resources/base/element/string.json"])
    for entry in strings["string"]:
        if entry["name"] == "card_name":
            entry["value"] = card.title
        if entry["name"] == "card_description":
            entry["value"] = card.intent
    files["entry/src/main/resources/base/element/string.json"] = _json(strings)
    form = json.loads(files["entry/src/main/resources/base/profile/form_config.json"])
    form["forms"][0]["name"] = card.card_id
    form["forms"][0]["supportDimensions"] = [size.replace("x", "*") for size in card.sizes]
    form["forms"][0]["defaultDimension"] = card.sizes[0].replace("x", "*")
    files["entry/src/main/resources/base/profile/form_config.json"] = _json(form)
    output.parent.mkdir(parents=True, exist_ok=True)
    pending = Path(tempfile.mkdtemp(prefix=".generate-", dir=output.parent))
    try:
        for name, content in files.items():
            target = _safe(pending, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        source = SourceManifest(
            schema_version="0.1.0",
            manifest_id="generated_source",
            card_id=card.card_id,
            revision=card.revision,
            template_id=manifest.template_id,
            template_revision=manifest.template_revision,
            files=[
                SourceFile(
                    path=name,
                    sha256=hashlib.sha256(data).hexdigest(),
                    bytes=len(data),
                    owner="generator" if data != _safe(template, name).read_bytes() else "template",
                )
                for name, data in sorted(files.items())
            ],
        )
        snapshot = WorkspaceSnapshot(pending, source)
        verify_snapshot(snapshot)
        # Reserve output exclusively; never replace an existing user directory.
        output.mkdir()
        try:
            for child in pending.iterdir():
                shutil.move(str(child), output / child.name)
        except BaseException:
            shutil.rmtree(output)
            raise
        return WorkspaceSnapshot(output, source)
    finally:
        shutil.rmtree(pending)
