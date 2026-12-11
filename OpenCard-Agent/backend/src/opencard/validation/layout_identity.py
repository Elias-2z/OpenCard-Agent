"""LayoutSpec-wide node identity checks shared by candidate and coverage gates."""

from opencard.contracts import LayoutSpec
from opencard.contracts.base import Issue
from opencard.contracts.internal import PortError, make_issue
from opencard.contracts.layout import Column, Grid, Row


def check_layout_identity(layout: LayoutSpec) -> list[Issue]:
    seen: dict[str, str] = {}
    issues = []
    for index, variant in enumerate(layout.variants):
        stack = [(variant.root, f"/variants/{index}/root")]
        while stack:
            node, location = stack.pop()
            if node.id in seen:
                issues.append(
                    make_issue(
                        "DUPLICATE_NODE_ID",
                        location + "/id",
                        f"Node ID {node.id!r} is already defined at {seen[node.id]}",
                    )
                )
            else:
                seen[node.id] = location + "/id"
            if isinstance(node, (Column, Row, Grid)):
                stack.extend(
                    reversed(
                        [
                            (child, f"{location}/children/{i}")
                            for i, child in enumerate(node.children)
                        ]
                    )
                )
    return issues


class LayoutIdentityError(PortError):
    def __init__(self, issues: list[Issue]) -> None:
        super().__init__("DUPLICATE_NODE_ID", "Layout node IDs must be globally unique")
        self.issues = issues
