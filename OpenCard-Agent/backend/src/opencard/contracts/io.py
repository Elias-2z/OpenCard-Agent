"""Strict, offline JSON Schema validation before typed model construction."""

import json
import math
from pathlib import Path
from typing import Any, cast

from jsonschema import Draft202012Validator
from pydantic import BaseModel, JsonValue, ValidationError
from referencing import Registry, Resource

from .artifacts import (
    CapabilityProfile,
    ChangeRequest,
    CodeChangeSet,
    RepairProposal,
    SourceManifest,
    TaskRequest,
    ValidationReport,
)
from .card import CardSpec
from .diagnostics import ContractDiagnostic, safe_pointer
from .feedback import CardFeedback
from .layout import LayoutSpec
from .messages import Message

MODELS: dict[str, type[BaseModel]] = {
    "card-spec": CardSpec,
    "layout-spec": LayoutSpec,
    "capability-profile": CapabilityProfile,
    "task-request": TaskRequest,
    "change-request": ChangeRequest,
    "code-change-set": CodeChangeSet,
    "repair-proposal": RepairProposal,
    "source-manifest": SourceManifest,
    "validation-report": ValidationReport,
    "feedback": CardFeedback,
    "message": Message,
}


class ContractError(ValueError):
    """Invalid input; messages deliberately avoid echoing user data."""

    def __init__(self, message: str, diagnostics: tuple[ContractDiagnostic, ...] = ()) -> None:
        super().__init__(message)
        self.diagnostics = diagnostics


def diagnostic_keys() -> set[str]:
    """Only trusted schema property names may appear in diagnostic pointers."""
    keys = {
        "entries",
        "status",
        "payload",
        "questions",
        "questionId",
        "reason",
        "question",
        "blocking",
        "choices",
        "id",
        "label",
    }

    def collect(value: Any) -> None:
        if isinstance(value, dict):
            keys.update(value.get("properties", {}))
            for child in value.values():
                collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)

    for path in schema_directory().glob("*.schema.json"):
        collect(json.loads(path.read_text()))
    return keys


def _pairs(
    pairs: list[tuple[str, Any]], *, allow_identical_model_keys: bool = False
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            if allow_identical_model_keys and json.dumps(value, sort_keys=True) == json.dumps(
                result[key], sort_keys=True
            ):
                continue
            raise ContractError("Duplicate JSON key", (ContractDiagnostic("DUPLICATE_JSON_KEY"),))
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


def parse_json(raw: bytes, *, allow_identical_model_keys: bool = False) -> JsonValue:
    """Parse bounded JSON. Model callers may normalize repeated identical members."""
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
            text,
            object_pairs_hook=lambda pairs: _pairs(
                pairs, allow_identical_model_keys=allow_identical_model_keys
            ),
            parse_float=_number,
            parse_constant=_constant,
        )
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ContractError("Invalid UTF-8 JSON") from exc
    return cast(JsonValue, data)


def parse_contract(kind: str, raw: bytes, schema_dir: Path | None = None) -> BaseModel:
    data = parse_json(raw)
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
        known = diagnostic_keys()
        diagnostics = tuple(
            ContractDiagnostic(
                str(error.validator),
                safe_pointer(error.absolute_path, known),
                "/" + "/".join(map(str, error.absolute_schema_path)),
            )
            for error in errors[:20]
        )
        raise ContractError("Schema rejected input", diagnostics)
    try:
        return MODELS[kind].model_validate(data)
    except ValidationError as exc:
        known = diagnostic_keys()
        diagnostics = tuple(
            ContractDiagnostic(e["type"], safe_pointer(e["loc"], known))
            for e in exc.errors(include_url=False, include_context=False, include_input=False)[:20]
        )
        raise ContractError("Typed contract rejected input", diagnostics) from None


def serialize_contract(value: BaseModel) -> bytes:
    data = (
        value.model_dump(by_alias=True, exclude_unset=True)
        if hasattr(value, "model_dump")
        else value
    )
    return (
        json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode("utf-8")
