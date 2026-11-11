from typing import Literal

from pydantic import JsonValue

from .base import ArtifactRef, CardArtifact, Contract, Size, Theme

ScalarType = Literal["string", "integer", "number", "boolean", "datetime", "image"]


class ItemField(Contract):
    id: str
    label: str
    type: ScalarType
    nullable: bool


class DataField(Contract):
    id: str
    label: str
    type: Literal["string", "integer", "number", "boolean", "datetime", "image", "record_list"]
    nullable: bool
    unit: str | None = None
    item_fields: list[ItemField] | None = None


class DataSource(Contract):
    mode: Literal["sample", "inline", "connector"]
    refresh: Literal["none", "manual", "provider_managed"]
    freshness_label: str
    connector_id: str | None = None


class DerivedField(Contract):
    id: str
    operation: Literal["count", "subtract", "ratio"]
    inputs: list[str]
    zero_denominator: Literal["null"] | None = None


class Asset(Contract):
    id: str
    path: str
    sha256: str
    media_type: Literal["image/png", "image/jpeg", "image/webp"]
    alt: str


class DataSpec(Contract):
    source: DataSource
    fields: list[DataField]
    derived: list[DerivedField]
    sample: dict[str, JsonValue]
    assets: list[Asset]


class Information(Contract):
    id: str
    kind: Literal["text", "metric", "progress", "list", "image"]
    field_ids: list[str]
    priority: Literal["primary", "secondary", "tertiary"]
    required_in: list[Size]
    label: str


class Style(Contract):
    theme: Theme
    density: Literal["comfortable", "compact"]
    accent: str


class Action(Contract):
    id: str
    type: Literal["open_app", "send_event"]
    label: str
    target_id: str


class Assumption(Contract):
    id: str
    text: str
    basis: Literal["user_explicit", "product_default", "inferred"]
    requires_confirmation: bool


class Acceptance(Contract):
    id: str
    description: str
    check: Literal["field_present", "size_covered", "action_present", "manual_review"]
    target_id: str
    required: bool


class CardSpec(CardArtifact):
    intent: str
    title: str
    locale: Literal["zh-CN"]
    timezone: Literal["Asia/Shanghai"]
    capability_profile_ref: ArtifactRef
    sizes: list[Size]
    data: DataSpec
    information: list[Information]
    style: Style
    actions: list[Action]
    assumptions: list[Assumption]
    acceptance: list[Acceptance]
