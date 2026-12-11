"""Keep explicit field context visible in flat static layouts."""

from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.base import Issue, Size
from opencard.contracts.display import DisplayTargets
from opencard.contracts.layout import Column, FieldText, LiteralText, Node, NodeStyle, Row, Text

from .presentation import Presentation
from .text_fallback import NEEDS_LABEL
from .text_repair import propose_text_repair


def preserve_text_context(
    card: CardSpec, presentation: Presentation, targets: DisplayTargets
) -> tuple[LayoutSpec, dict[Size, Issue], set[Size]]:
    layout = presentation.layout.model_copy(deep=True)
    labels = {field.id: field.label.strip() for field in card.data.fields}
    used_ids: set[str] = set()
    stack = [variant.root for variant in layout.variants]
    while stack:
        node = stack.pop()
        used_ids.add(node.id)
        if isinstance(node, Column) or node.type in ("row", "grid"):
            stack.extend(node.children)

    def available_id(node_id: str) -> str:
        while node_id in used_ids:
            node_id += "_"
        used_ids.add(node_id)
        return node_id

    def caption(node_id: str, label: str) -> Text:
        return Text(
            id=available_id(node_id),
            type="text",
            value=LiteralText(literal=label),
            max_lines=1,
            overflow="wrap",
            style=NodeStyle(role="caption"),
        )

    issues: dict[Size, Issue] = {}
    repaired_sizes: set[Size] = set()
    for index, variant in enumerate(layout.variants):
        if presentation.modes.get(variant.size) in (
            "entry_list",
            "comparison",
            "text_fallback",
            "native_reading_progress",
            "native_activity_progress",
        ):
            continue
        root = variant.root
        if not isinstance(root, Column) or not all(isinstance(n, Text) for n in root.children):
            continue
        children: list[Node] = []
        first_field_end = 0
        add_title = len(root.children) == 2 and all(
            isinstance(n, Text) and isinstance(n.value, FieldText) for n in root.children
        )
        if add_title and all(
            card.title not in str(card.data.sample[n.value.field])
            for n in root.children
            if isinstance(n, Text) and isinstance(n.value, FieldText)
        ):
            children.append(caption(f"context_heading_{root.id}", card.title))
        for node in root.children:
            assert isinstance(node, Text)
            if isinstance(node.value, FieldText):
                label = labels[node.value.field]
                value = card.data.sample[node.value.field]
                previous = children[-1] if children else None
                labeled = (
                    isinstance(previous, Text)
                    and isinstance(previous.value, LiteralText)
                    and label in previous.value.literal
                )
                if (
                    label
                    and isinstance(value, str)
                    and not labeled
                    and NEEDS_LABEL.fullmatch(value)
                ):
                    children.append(caption(f"context_label_{node.id}", label))
            children.append(node)
            if isinstance(node.value, FieldText) and not first_field_end:
                first_field_end = len(children)
        if len(children) == len(root.children):
            continue
        root.children = children
        fit = propose_text_repair(
            card,
            layout,
            targets,
            only_size=variant.size,
            preserve_all_text=True,
            compact_focus=variant.size in presentation.modes,
            metric_field=presentation.metric_fields.get(variant.size),
        )
        if fit.issues and variant.size == "2x2":
            # Keep all content and use readable body type when the small card is crowded.
            for node in root.children:
                if isinstance(node, Text) and node.style and node.style.role == "hero":
                    node.style.role = "body"
            fit = propose_text_repair(
                card,
                layout,
                targets,
                only_size=variant.size,
                preserve_all_text=True,
                compact_focus=variant.size in presentation.modes,
                metric_field=presentation.metric_fields.get(variant.size),
            )
        if fit.issues and variant.size == "2x4" and 0 < first_field_end < len(children):
            variant.root = Row(
                id=root.id,
                type="row",
                gap="lg",
                children=[
                    Column(
                        id=available_id(f"context_left_{root.id}"),
                        type="column",
                        gap="sm",
                        children=children[:first_field_end],
                    ),
                    Column(
                        id=available_id(f"context_right_{root.id}"),
                        type="column",
                        gap="sm",
                        children=children[first_field_end:],
                    ),
                ],
            )
            fit = propose_text_repair(
                card,
                layout,
                targets,
                only_size=variant.size,
                preserve_all_text=True,
                two_zone=True,
                metric_field=presentation.metric_fields.get(variant.size),
            )
        if fit.issues:
            issues.update(fit.issues_by_size)
        else:
            layout.variants[index] = fit.layout.variants[index]
            repaired_sizes.add(variant.size)
    if repaired_sizes:
        layout.revision += 1
    return layout, issues, repaired_sizes
