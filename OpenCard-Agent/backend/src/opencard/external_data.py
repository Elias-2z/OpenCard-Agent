"""Normalize a bounded snapshot without giving the model ownership of its facts."""

import hashlib
import json
import math
import re
from dataclasses import dataclass
from typing import cast

from pydantic import JsonValue, ValidationError

from opencard.contracts.base import Size
from opencard.contracts.card import CardSpec, DataField, DataSource, DataSpec, ItemField, ScalarType
from opencard.contracts.diagnostics import ContractDiagnostic
from opencard.contracts.external import (
    EXTERNAL_PROGRESS_ID,
    EXTERNAL_SNAPSHOT_LABEL,
    ExternalField,
    ExternalRequest,
)
from opencard.contracts.internal import PortError
from opencard.contracts.io import ContractError, parse_json
from opencard.contracts.layout import Column, Grid, LayoutSpec, LiteralText, Row, Text
from opencard.generation.entries import parse_entry
from opencard.generation.timeline import EVENT_FIELDS, valid_schedule
from opencard.generation.trend import POINT_FIELDS, valid_series

MAX_BYTES = 64 * 1024
_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}")
_CREDENTIAL_KEYS = {"apikey", "accesstoken", "refreshtoken", "password", "secret", "authorization"}


def _error(
    rule: str, message: str, location: str = "/data", *, code: str = "INVALID_EXTERNAL_DATA"
) -> PortError:
    return PortError(code, message, diagnostics=(ContractDiagnostic(rule, location),))


def read_external(raw: bytes | dict[str, JsonValue]) -> ExternalRequest:
    try:
        if not isinstance(raw, bytes):
            raw = json.dumps(raw, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if len(raw) > MAX_BYTES:
            raise _error("INPUT_TOO_LARGE", "External JSON must be at most 64 KiB", "/")
        value = parse_json(raw)
        # Reject escaped lone surrogates before the request reaches SQLite or disk.
        json.dumps(value, ensure_ascii=False).encode("utf-8")
        return ExternalRequest.model_validate(value)
    except ValidationError as exc:
        issue = exc.errors(include_input=False, include_context=False, include_url=False)[0]
        key = issue["loc"][0] if issue["loc"] else None
        known = {field.alias for field in ExternalRequest.model_fields.values()}
        where = f"/{key}" if key in known else "/"
        raise _error(
            str(issue["type"]), "Missing or invalid external request property", where
        ) from None
    except (ContractError, ValueError, TypeError, RecursionError):
        raise _error("INVALID_JSON", "Expected bounded UTF-8 JSON with unique keys", "/") from None


def _pointer(parent: str, key: str) -> str:
    return parent + "/" + key.replace("~", "~0").replace("/", "~1")


def _check_value(value: JsonValue, depth: int = 0) -> None:
    if depth > 4:
        raise _error("MAX_DEPTH", "Data supports at most four nested object or array levels")
    if isinstance(value, str):
        if len(value) > 240 or any(0xD800 <= ord(c) <= 0xDFFF for c in value):
            raise _error(
                "INVALID_TEXT", "Data text must be valid Unicode and at most 240 characters"
            )
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        if abs(value) > 2**53 - 1 or not math.isfinite(value):
            raise _error("NUMBER_RANGE", "Numbers must be finite and within the safe integer range")
    elif isinstance(value, dict):
        for key, child in value.items():
            if not key.strip() or len(key) > 64 or any(ord(c) < 32 for c in key):
                raise _error("INVALID_KEY", "Data keys must contain 1..64 printable characters")
            if re.sub(r"[^a-z]", "", key.lower()) in _CREDENTIAL_KEYS:
                raise _error("CREDENTIAL_FIELD", "Remove credential fields before submission")
            _check_value(child, depth + 1)
    elif isinstance(value, list):
        if len(value) > 24:
            raise _error("ARRAY_LIMIT", "Arrays contain at most 24 items")
        for child in value:
            _check_value(child, depth + 1)


def _text(value: JsonValue) -> str:
    if isinstance(value, str):
        return value
    if value is None:
        return "未提供"
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _kind(value: JsonValue) -> str:
    if isinstance(value, list):
        if value and all(
            isinstance(item, dict) and item.keys() == {"name", "status", "due"} for item in value
        ):
            return "checklist"
        if value and all(
            isinstance(item, dict) and item.keys() == {"label", "value"} for item in value
        ):
            return "series"
        if value and all(
            isinstance(item, dict) and item.keys() == {"time", "event"} for item in value
        ):
            return "schedule"
        return "array"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    return "string"


@dataclass(frozen=True)
class Mapping:
    paths: tuple[str, ...]
    type: str
    description: str | None
    required_in: tuple[Size, ...]


@dataclass(frozen=True)
class ExternalSnapshot:
    request: ExternalRequest
    data: DataSpec
    mapping: dict[str, Mapping]

    @property
    def title(self) -> str:
        return self.request.title or self.request.source

    def context(self) -> dict[str, object]:
        return {
            "source": self.request.source,
            "title": self.title,
            "theme": self.request.theme,
            "constraints": self.request.constraints,
            "fields": self.data.model_dump(mode="json", by_alias=True, exclude_none=True),
            "mapping": {
                key: {
                    "paths": item.paths,
                    "type": item.type,
                    "description": item.description,
                    "requiredIn": item.required_in,
                }
                for key, item in self.mapping.items()
            },
        }


def normalize_external(request: ExternalRequest) -> ExternalSnapshot:
    if len(request.model_dump_json(by_alias=True).encode("utf-8")) > MAX_BYTES:
        raise _error("INPUT_TOO_LARGE", "External JSON must be at most 64 KiB", "/")
    if any(
        not text.strip() for text in (request.source, request.description, request.title or "title")
    ):
        raise _error("BLANK_TEXT", "Source, description and declared title cannot be blank", "/")
    if len(set(request.sizes)) != len(request.sizes):
        raise _error("DUPLICATE_SIZE", "Target sizes must be unique", "/sizes")
    _check_value(request.data)
    for constraint in request.constraints:
        _check_value(constraint)
    mapping: dict[str, Mapping] = {}
    fields: list[DataField] = []
    sample: dict[str, JsonValue] = {}
    leaves: dict[str, JsonValue] = {}

    def add(
        field: DataField,
        value: JsonValue,
        paths: tuple[str, ...],
        kind: str,
        meta: ExternalField,
    ) -> None:
        if field.id in mapping:
            raise _error("DUPLICATE_FIELD_ID", "Use unique explicit field IDs", "/fields")
        if len(fields) >= 32:
            raise _error("FIELD_LIMIT", "A snapshot can produce at most 32 fields")
        fields.append(field)
        sample[field.id] = value
        mapping[field.id] = Mapping(paths, kind, meta.description, tuple(meta.required_in))

    def visit(parent: str, key: str, value: JsonValue) -> None:
        path = _pointer(parent, key)
        if isinstance(value, dict):
            if not value:
                raise _error("EMPTY_OBJECT", "Remove empty objects or supply their data")
            for name, child in value.items():
                visit(path, name, child)
            return
        leaves[path] = value
        meta = request.fields.get(path, ExternalField())
        if not set(meta.required_in) <= set(request.sizes) or len(set(meta.required_in)) != len(
            meta.required_in
        ):
            raise _error(
                "FIELD_SIZES", "Field requiredIn must contain unique requested sizes", "/fields"
            )
        label = meta.label or key
        if not label.strip() or (meta.unit is not None and not meta.unit.strip()):
            raise _error("BLANK_LABEL", "Field label and unit cannot be blank", "/fields")
        field_id = meta.id or (
            key
            if not parent and _ID.fullmatch(key)
            else "field_" + hashlib.sha256(path.encode()).hexdigest()[:20]
        )
        if field_id == EXTERNAL_PROGRESS_ID:
            raise _error(
                "RESERVED_FIELD_ID", "The progress field ID is assigned by the interface", "/fields"
            )
        kind = _kind(value)
        if value is None:
            if path in request.fields and not meta.nullable:
                raise _error("NULL_FIELD", "A declared null field must allow nullable", "/fields")
            kind = meta.type or "null"
        elif meta.type is not None and not (
            meta.type == kind
            or (meta.type == "number" and kind == "integer")
            or (meta.type == "array" and isinstance(value, list))
        ):
            raise _error(
                "FIELD_TYPE", "Declared field type differs from the supplied value", "/fields"
            )
        else:
            kind = meta.type or kind
        if value is not None and kind == "checklist":
            if not isinstance(value, list) or not value or meta.unit:
                raise _error(
                    "CHECKLIST_SHAPE", "A checklist needs nonempty name/status/due records"
                )
            for index, item in enumerate(value):
                if not isinstance(item, dict):
                    raise _error("CHECKLIST_SHAPE", "A checklist needs name/status/due records")
                item_name, status, due = (item.get(k) for k in ("name", "status", "due"))
                if not all(isinstance(v, str) and v.strip() for v in (item_name, status, due)):
                    raise _error("CHECKLIST_SHAPE", "Checklist name, status and due must be text")
                rendered = f"{item_name} · {status}｜{due}"
                if not parse_entry("状态条目", rendered) or len(rendered) > 96:
                    raise _error(
                        "CHECKLIST_LIMIT", "Use short checklist text and plain status/deadline"
                    )
                item_path = _pointer(path, str(index))
                suffix = hashlib.sha256(item_path.encode()).hexdigest()[:16]
                add(
                    DataField(
                        id=f"{field_id[:46]}_{suffix}",
                        label="状态条目",
                        type="string",
                        nullable=False,
                    ),
                    rendered,
                    (item_path,),
                    kind,
                    meta,
                )
            return
        if value is not None and kind in {"series", "schedule"}:
            columns = POINT_FIELDS if kind == "series" else EVENT_FIELDS
            record = DataField(
                id=field_id,
                label=label,
                type="record_list",
                nullable=False,
                unit=meta.unit,
                item_fields=[
                    ItemField(id=key, label=label, type=cast(ScalarType, kind), nullable=nullable)
                    for key, label, kind, nullable in columns
                ],
            )
            validate = valid_series if kind == "series" else valid_schedule
            if not validate(record, value):
                raise _error("RECORD_SHAPE", "Invalid or unsupported series/schedule values")
            add(record, value, (path,), kind, meta)
            return
        text = _text(value)
        if not text.strip():
            raise _error("EMPTY_TEXT", "Supply nonblank text or use an explicit null")
        if len(text) > 480:
            raise _error("DISPLAY_LIMIT", "Flattened text exceeds 480 characters")
        # Text is the implemented scalar contract. Preserve source type in the mapping.
        rendered = f"{label} {text}" if kind == "array" or value is None else text
        if meta.unit:
            rendered += f" {meta.unit}"
        add(
            DataField(id=field_id, label=label, type="string", nullable=False),
            rendered,
            (path,),
            kind,
            meta,
        )

    for name, item in request.data.items():
        visit("", name, item)
    if set(request.fields) - leaves.keys():
        raise _error("MISSING_FIELD", "Every metadata key must point to a supplied leaf", "/fields")
    if request.progress:
        progress = request.progress
        numerator, denominator = leaves.get(progress.value), leaves.get(progress.total)
        if (
            not isinstance(numerator, (int, float))
            or isinstance(numerator, bool)
            or not isinstance(denominator, (int, float))
            or isinstance(denominator, bool)
            or not 0 <= numerator <= denominator
            or denominator == 0
            or progress.value == progress.total
            or not progress.label.strip()
        ):
            raise _error(
                "INVALID_PROGRESS",
                "Progress requires two numeric fields with 0 ≤ value ≤ total and total > 0",
                "/progress",
            )
        units = {
            unit
            for pointer in (progress.value, progress.total)
            if (unit := request.fields.get(pointer, ExternalField()).unit) is not None
        }
        if progress.unit is not None:
            if not progress.unit.strip():
                raise _error("PROGRESS_UNIT", "Progress unit cannot be blank", "/progress/unit")
            units.add(progress.unit)
        if len(units) > 1:
            raise _error("PROGRESS_UNIT", "Progress values must have matching units", "/progress")
        unit = next(iter(units), "")
        add(
            DataField(id=EXTERNAL_PROGRESS_ID, label=progress.label, type="string", nullable=False),
            f"{_text(numerator)}/{_text(denominator)}{unit}",
            (progress.value, progress.total),
            "progress",
            ExternalField(required_in=request.sizes),
        )
    return ExternalSnapshot(
        request,
        DataSpec(
            source=DataSource(
                mode="sample", refresh="none", freshness_label=EXTERNAL_SNAPSHOT_LABEL
            ),
            fields=fields,
            sample=sample,
            derived=[],
            assets=[],
        ),
        mapping,
    )


def check_external_card(snapshot: ExternalSnapshot, card: CardSpec) -> None:
    covered: dict[str, set[Size]] = {}
    labels = {field.id: field.label for field in snapshot.data.fields}
    for info in card.information:
        if len(info.field_ids) != 1 or labels.get(info.field_ids[0]) != info.label:
            raise _error(
                "INVALID_BINDING_LABEL",
                "Information must bind exactly one supplied field with its original label",
                "/information",
                code="INVALID_AGENT_OUTPUT",
            )
        covered.setdefault(info.field_ids[0], set()).update(info.required_in)
    paths_shown = {
        path for key, sizes in covered.items() if sizes for path in snapshot.mapping[key].paths
    }
    for field, item in snapshot.mapping.items():
        if (
            not set(item.required_in) <= covered.get(field, set())
            or not set(item.paths) <= paths_shown
        ):
            raise _error(
                "MISSING_BINDING",
                "Preserve requested field coverage across card sizes",
                "/information",
                code="INVALID_AGENT_OUTPUT",
            )


def check_external_layout(snapshot: ExternalSnapshot, layout: LayoutSpec) -> None:
    for variant in layout.variants:
        stack = [variant.root]
        while stack:
            node = stack.pop()
            if isinstance(node, (Column, Row, Grid)):
                stack.extend(node.children)
            elif isinstance(node, Text) and isinstance(node.value, LiteralText):
                if node.value.literal != snapshot.title:
                    raise _error(
                        "UNBOUND_LITERAL",
                        "Only the supplied card title may be literal",
                        "/variants",
                        code="INVALID_AGENT_OUTPUT",
                    )
