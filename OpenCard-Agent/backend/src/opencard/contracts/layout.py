from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from .base import ArtifactRef, CardArtifact, Contract, Size, Theme

Gap = Literal["sm", "md", "lg"]


class NodeStyle(Contract):
    role: Literal["title", "hero", "body", "caption"] | None = None
    color: Literal["primary_text", "secondary_text", "accent"] | None = None
    align: Literal["start", "center", "end"] | None = None


class NodeBase(Contract):
    id: str
    style: NodeStyle | None = None
    information_id: str | None = None
    action_id: str | None = None


class Column(NodeBase):
    type: Literal["column"]
    gap: Gap
    children: list[Node]


class Row(NodeBase):
    type: Literal["row"]
    gap: Gap
    children: list[Node]


class Grid(NodeBase):
    type: Literal["grid"]
    columns: int
    gap: Gap
    children: list[Node]


class LiteralText(Contract):
    literal: str


class FieldText(Contract):
    field: str
    format: Literal["plain", "integer", "decimal1", "percent0", "date", "time", "datetime"]


class Text(NodeBase):
    type: Literal["text"]
    value: LiteralText | FieldText
    max_lines: int
    overflow: Literal["wrap", "ellipsis"]


class Metric(NodeBase):
    type: Literal["metric"]
    field: str
    label: str
    unit: str


class Progress(NodeBase):
    type: Literal["progress"]
    value_field: str
    max_field: str
    show_label: bool


class Image(NodeBase):
    type: Literal["image"]
    asset_field: str
    fit: Literal["cover", "contain"]
    aspect_ratio: Literal["1:1", "4:3", "16:9"]
    alt: str


class ListItem(Contract):
    title_field: str
    subtitle_field: str | None = None
    image_field: str | None = None


class ItemList(NodeBase):
    type: Literal["list"]
    field: str
    max_items: int
    item: ListItem
    empty_text: str


Node = Annotated[
    Column | Row | Grid | Text | Metric | Progress | Image | ItemList, Field(discriminator="type")
]
for container in (Column, Row, Grid):
    container.model_rebuild()


class Omission(Contract):
    information_id: str
    reason: str


class Variant(Contract):
    size: Size
    padding: Gap
    root: Node
    omitted_information: list[Omission]
    empty_state: str


class Rationale(Contract):
    information_id: str
    decision: str


class LayoutSpec(CardArtifact):
    card_spec_ref: ArtifactRef
    theme: Theme
    variants: list[Variant]
    rationale: list[Rationale]
