"""Pure coverage checks, independent of SDK, files, model calls and capability admission."""

from dataclasses import dataclass

from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.layout import Column, FieldText, Grid, Row


@dataclass(frozen=True)
class CoverageIssue:
    code: str
    location: str


def check_layout_coverage(layout: LayoutSpec, card: CardSpec) -> list[CoverageIssue]:
    issues: list[CoverageIssue] = []
    sizes = [v.size for v in layout.variants]
    if len(set(sizes)) != len(sizes) or set(sizes) != set(card.sizes):
        issues.append(CoverageIssue("SIZE_COVERAGE_MISMATCH", "/variants"))
    information = {i.id: i for i in card.information}
    fields = {f.id: f for f in card.data.fields}
    for index, variant in enumerate(layout.variants):
        covered: set[str] = set()
        stack = [(variant.root, f"/variants/{index}/root")]
        while stack:
            node, location = stack.pop()
            if isinstance(node, (Column, Row, Grid)):
                if node.information_id:
                    issues.append(CoverageIssue("INVALID_CONTAINER_COVERAGE", location))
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
                issues.append(CoverageIssue("BINDING_NOT_FOUND", location))
                continue
            if node.information_id:
                info = information.get(node.information_id)
                if info is None:
                    issues.append(CoverageIssue("INFORMATION_NOT_FOUND", location))
                elif info.kind != node.type or info.field_ids != bound:
                    issues.append(CoverageIssue("INFORMATION_BINDING_MISMATCH", location))
                elif node.type in ("metric", "progress") and any(
                    fields[f].type not in ("integer", "number") for f in bound
                ):
                    issues.append(CoverageIssue("DATA_TYPE_MISMATCH", location))
                else:
                    covered.add(info.id)
        omitted = [o.information_id for o in variant.omitted_information]
        for info in card.information:
            if variant.size in info.required_in:
                if info.id not in covered:
                    issues.append(
                        CoverageIssue("REQUIRED_INFORMATION_MISSING", f"/variants/{index}")
                    )
                if info.id in omitted:
                    issues.append(
                        CoverageIssue("REQUIRED_INFORMATION_OMITTED", f"/variants/{index}")
                    )
            elif info.id not in covered and info.id not in omitted:
                issues.append(CoverageIssue("OMISSION_NOT_RECORDED", f"/variants/{index}"))
        if any(i not in information for i in omitted):
            issues.append(
                CoverageIssue("INFORMATION_NOT_FOUND", f"/variants/{index}/omittedInformation")
            )
    return issues
