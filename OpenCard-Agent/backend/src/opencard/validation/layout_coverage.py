"""Pure coverage checks, independent of SDK, files, model calls and capability admission."""

from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.base import Issue
from opencard.contracts.internal import make_issue
from opencard.contracts.layout import Column, FieldText, Grid, Row

from .layout_identity import check_layout_identity


def _issue(code: str, location: str) -> Issue:
    return make_issue(code, location, "Layout coverage constraint: " + code)


def check_layout_coverage(layout: LayoutSpec, card: CardSpec) -> list[Issue]:
    issues: list[Issue] = check_layout_identity(layout)
    sizes = [v.size for v in layout.variants]
    if len(set(sizes)) != len(sizes) or set(sizes) != set(card.sizes):
        issues.append(_issue("SIZE_COVERAGE_MISMATCH", "/variants"))
    information = {i.id: i for i in card.information}
    fields = {f.id: f for f in card.data.fields}
    for index, variant in enumerate(layout.variants):
        bound_by_information: dict[str, set[str]] = {}
        stack = [(variant.root, f"/variants/{index}/root")]
        while stack:
            node, location = stack.pop()
            if isinstance(node, (Column, Row, Grid)):
                if node.information_id:
                    issues.append(_issue("INVALID_CONTAINER_COVERAGE", location))
                stack.extend(
                    (child, f"{location}/children/{i}") for i, child in enumerate(node.children)
                )
                continue
            bound: list[str] = []
            if node.type in ("metric", "list"):
                bound = [node.field]
            elif node.type == "progress":
                bound = [node.value_field, node.max_field]
            elif node.type == "image":
                bound = [node.asset_field]
            elif node.type == "text" and isinstance(node.value, FieldText):
                bound = [node.value.field]
            if any(f not in fields for f in bound):
                issues.append(_issue("BINDING_NOT_FOUND", location))
                continue
            if node.information_id:
                info = information.get(node.information_id)
                if info is None:
                    issues.append(_issue("INFORMATION_NOT_FOUND", location))
                elif info.kind != node.type or (
                    info.field_ids != bound
                    and not (node.type == "text" and len(bound) == 1 and bound[0] in info.field_ids)
                ):
                    issues.append(_issue("INFORMATION_BINDING_MISMATCH", location))
                elif node.type in ("metric", "progress") and any(
                    fields[f].type not in ("integer", "number") for f in bound
                ):
                    issues.append(_issue("DATA_TYPE_MISMATCH", location))
                else:
                    bound_by_information.setdefault(info.id, set()).update(bound)
        omitted = [o.information_id for o in variant.omitted_information]
        for info in card.information:
            bound_fields = bound_by_information.get(info.id)
            covered = bound_fields is not None and bound_fields == set(info.field_ids)
            if info.kind == "text" and bound_fields is not None:
                covered = covered and len(bound_fields) == len(info.field_ids)
            if bound_fields and not covered:
                issues.append(_issue("INFORMATION_BINDING_INCOMPLETE", f"/variants/{index}"))
            if variant.size in info.required_in:
                if not covered:
                    issues.append(_issue("REQUIRED_INFORMATION_MISSING", f"/variants/{index}"))
                if info.id in omitted:
                    issues.append(_issue("REQUIRED_INFORMATION_OMITTED", f"/variants/{index}"))
            elif not covered and info.id not in omitted:
                issues.append(_issue("OMISSION_NOT_RECORDED", f"/variants/{index}"))
        if any(i not in information for i in omitted):
            issues.append(_issue("INFORMATION_NOT_FOUND", f"/variants/{index}/omittedInformation"))
    return issues
