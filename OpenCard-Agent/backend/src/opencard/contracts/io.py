"""Strict, offline JSON Schema validation before typed model construction."""

import json
import math
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from .artifacts import CapabilityProfile, TaskRequest
from .base import Contract
from .card import CardSpec
from .layout import LayoutSpec

MODELS: dict[str, type[Contract]] = {
    "card-spec": CardSpec,
    "layout-spec": LayoutSpec,
    "capability-profile": CapabilityProfile,
    "task-request": TaskRequest,
}


class ContractError(ValueError):
    """Invalid input; messages deliberately avoid echoing user data."""


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Duplicate JSON key")
        result[key] = value
    return result


def _number(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ContractError("Non-finite number")
    return number


def _constant(value: str) -> None:
    raise ContractError("Non-finite JSON constant")


def schema_directory() -> Path:
    bundled = Path(__file__).parent / "schemas"
    return bundled if bundled.exists() else Path(__file__).resolve().parents[4] / "schemas/v0.1"


def parse_contract(kind: str, raw: bytes, schema_dir: Path | None = None) -> Any:
    if len(raw) > 2 * 1024 * 1024:
        raise ContractError("Input exceeds 2 MiB")
    try:
        text = raw.decode("utf-8")
        depth = 0
        quoted = escaped = False
        for char in text:
            if quoted:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    quoted = False
            elif char == '"':
                quoted = True
            elif char in "[{":
                depth += 1
                if depth > 64:
                    raise ContractError("Input nesting exceeds 64")
            elif char in "]}":
                depth -= 1
        data = json.loads(
            text, object_pairs_hook=_pairs, parse_float=_number, parse_constant=_constant
        )
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ContractError("Invalid UTF-8 JSON") from exc
    directory = schema_dir or schema_directory()
    schemas = {
        p.stem.removesuffix(".schema"): json.loads(p.read_text())
        for p in directory.glob("*.schema.json")
    }
    if kind not in schemas or kind == "common":
        raise ContractError("Unknown contract kind")
    registry = Registry().with_resources(
        (s["$id"], Resource.from_contents(s)) for s in schemas.values()
    )
    errors = list(Draft202012Validator(schemas[kind], registry=registry).iter_errors(data))
    if errors:
        raise ContractError("Schema rejected input at " + "/".join(map(str, errors[0].path)))
    model = MODELS.get(kind)
    return model.model_validate(data) if model else data


def serialize_contract(value: Any) -> bytes:
    data = (
        value.model_dump(by_alias=True, exclude_unset=True)
        if hasattr(value, "model_dump")
        else value
    )
    return (
        json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode("utf-8")
