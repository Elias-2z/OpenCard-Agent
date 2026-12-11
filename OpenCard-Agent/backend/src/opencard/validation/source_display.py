"""Audit required plain text in the emitted static card for each size."""

import hashlib
import json
import re
from collections import Counter
from collections.abc import Collection

from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.base import Size
from opencard.contracts.layout import Column, FieldText, Grid, Row, Text, Variant

_SIZE_BRANCH = re.compile(
    r"^    (?:if \(this\.dimension === [234]\) \{|\} else if "
    r"\(this\.dimension === [234]\) \{|\} else \{)\s*$",
    re.MULTILINE,
)
_TEXT = re.compile(r'^\s*(Text|Span)\(("(?:[^"\\]|\\.)*")\)', re.MULTILINE)
_SEPARATOR = re.compile(r"[\s\u200b\u2060]+")


def _normalize(value: str) -> str:
    return _SEPARATOR.sub("", value)


def _literal_text(source: str) -> list[str]:
    values: list[str] = []
    previous = ""
    for match in _TEXT.finditer(source):
        kind, literal = match.groups()
        value = json.loads(literal)
        if kind == previous == "Span":
            values[-1] += value
        else:
            values.append(value)
        previous = kind
    return values


def source_text_by_size(layout: LayoutSpec, source: bytes) -> dict[Size, list[str]]:
    """Extract emitted literal Text/Span content, keeping the original visible wording."""
    arkts = source.decode()
    branches = _SIZE_BRANCH.split(arkts)[1:] if len(layout.variants) > 1 else [arkts]
    if len(branches) != len(layout.variants):
        return {}
    return {
        variant.size: _literal_text(branch)
        for variant, branch in zip(layout.variants, branches, strict=True)
    }


def _required_plain_fields(card: CardSpec, variant: Variant) -> dict[str, set[str]]:
    required = {item.id: item for item in card.information if variant.size in item.required_in}
    field_labels = {field.id: field.label for field in card.data.fields if field.type == "string"}
    result: dict[str, set[str]] = {}
    stack = [variant.root]
    while stack:
        node = stack.pop()
        if isinstance(node, (Column, Row, Grid)):
            stack.extend(reversed(node.children))
        elif (
            isinstance(node, Text)
            and isinstance(node.value, FieldText)
            and node.value.format == "plain"
            and node.value.field in field_labels
            and (item := required.get(node.information_id or "")) is not None
        ):
            field = node.value.field
            value = card.data.sample.get(field)
            if isinstance(value, str) and _normalize(value):
                labels = {_normalize(field_labels[field]), _normalize(item.label)} - {""}
                result.setdefault(field, set()).update(labels)
    return result


def _text_issues(
    card: CardSpec, fields: dict[str, set[str]], texts: list[str]
) -> list[dict[str, str]]:
    values = {field: _normalize(str(card.data.sample[field])) for field in fields}
    counts = Counter(values.values())
    used: set[int] = set()
    issues = []
    for field, value in values.items():
        labels = fields[field]
        inline = {f"{label}{sep}{value}" for label in labels for sep in ("", ":", "：", "·")}
        candidates = [index for index, text in enumerate(texts) if text == value or text in inline]
        if not candidates:
            issues.append({"code": "REQUIRED_TEXT_VALUE_MISSING", "fieldId": field})
        elif counts[value] > 1:
            labeled = next(
                (
                    index
                    for index in candidates
                    if index not in used
                    and (texts[index] in inline or (index > 0 and texts[index - 1] in labels))
                ),
                None,
            )
            if labeled is None:
                issues.append({"code": "REQUIRED_TEXT_LABEL_MISSING", "fieldId": field})
            else:
                used.add(labeled)
    if texts.count(_normalize(card.title)) > 1:
        issues.append({"code": "DUPLICATE_CARD_TITLE"})
    return issues


def audit_source_display(
    card: CardSpec,
    layout: LayoutSpec,
    source: bytes,
    *,
    specialized_sizes: Collection[Size] = (),
) -> dict[str, object]:
    """Check literal Text/Span output. This does not measure rendering or clipping."""
    views = source_text_by_size(layout, source)
    sizes: list[dict[str, object]] = []
    for variant in layout.variants:
        fields = _required_plain_fields(card, variant)
        issues: list[dict[str, str]] = []
        if variant.size in specialized_sizes or not fields:
            status = "NOT_RUN"
            fields = {}
        else:
            if variant.size in views:
                issues = _text_issues(card, fields, [_normalize(s) for s in views[variant.size]])
            else:
                issues = [{"code": "SIZE_TEXT_BRANCH_MISSING"}]
            status = "FAIL" if issues else "PASS"
        sizes.append(
            {
                "size": variant.size,
                "status": status,
                "checkedFieldIds": list(fields),
                "issues": issues,
            }
        )
    statuses = {entry["status"] for entry in sizes}
    return {
        "kind": "source_display_audit",
        "sourceSha256": hashlib.sha256(source).hexdigest(),
        "visualVerified": False,
        "status": "FAIL" if "FAIL" in statuses else "PASS" if "PASS" in statuses else "NOT_RUN",
        "sizes": sizes,
    }
