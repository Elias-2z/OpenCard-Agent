import argparse
import asyncio
import hashlib
import json
from pathlib import Path

from opencard.contracts import CardSpec, LayoutSpec, parse_contract, serialize_contract
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import RunContext, ToolchainConfig
from opencard.contracts.layout import Column, FieldText, LiteralText, NodeStyle, Text
from opencard.execution import HvigorBuildRunner
from opencard.generation import generate_project, verify_snapshot
from opencard.generation.text_repair import propose_text_repair

ROOT = Path(__file__).resolve().parents[3]
CASES = {"meeting": "meeting_time", "reading": "reading_progress"}


def focus_layout(card, baseline, targets, field):
    for role in ("hero", "title"):
        layout = baseline.model_copy(deep=True)
        variant = layout.variants[0]
        assert variant.size == "2x2" and isinstance(variant.root, Column)
        nodes = variant.root.children
        assert all(isinstance(node, Text) for node in nodes)
        heading = next(
            node
            for node in nodes
            if isinstance(node.value, LiteralText) and node.value.literal == card.title
        )
        focus = next(
            node
            for node in nodes
            if isinstance(node.value, FieldText) and node.value.field == field
        )
        support = [node for node in nodes if node not in (heading, focus)]
        heading.style = NodeStyle(role="title", color="secondary_text")
        focus.style = NodeStyle(role=role, color="accent")
        focus.max_lines = 1
        for index, node in enumerate(support):
            assert isinstance(node, Text)
            node.style = NodeStyle(
                role="body" if index == 0 else "caption",
                color="primary_text" if index == 0 else "secondary_text",
            )
        variant.root.children = [heading, focus, *support]
        variant.root.gap = "md"
        variant.padding = "sm"
        proposed = propose_text_repair(card, layout, targets, compact_focus=True)
        repaired = proposed.layout.variants[0].root.children[1]
        if not proposed.issues and repaired.max_lines == 1:
            return proposed.layout.model_copy(update={"revision": baseline.revision + 1}), role
    return baseline, "baseline"


def write_snapshot(
    folder,
    card_path,
    layout,
    *,
    compact_focus=False,
    two_zone=False,
    reading_progress_field=None,
    grouped_reading=False,
    paired_reading=False,
):
    folder.mkdir()
    path = folder / "layout-spec.json"
    path.write_bytes(serialize_contract(layout))
    snapshot = generate_project(
        card_path,
        path,
        ROOT / "examples/baseline-card",
        ROOT / "schemas/examples/v0.1/source-manifest.json",
        folder / "source",
        compact_focus=compact_focus,
        two_zone=two_zone,
        reading_progress_field=reading_progress_field,
        grouped_reading=grouped_reading,
        paired_reading=paired_reading,
    )
    (folder / "source-manifest.json").write_bytes(serialize_contract(snapshot.manifest))
    return snapshot


async def run(out, config):
    out.mkdir()
    raw_targets = json.loads(
        (ROOT / "backend/examples/display-targets-three-sizes.json").read_text()
    )
    raw_targets["sizes"] = ["2x2"]
    raw_targets["profiles"] = [p for p in raw_targets["profiles"] if p["size"] == "2x2"]
    targets = DisplayTargets.model_validate_json(json.dumps(raw_targets))
    (out / "targets.json").write_text(targets.model_dump_json(by_alias=True, indent=2))
    summary = {}
    for scenario, field in CASES.items():
        archived = ROOT / "docs/logs/deepseek-varied-cards-20261117" / scenario
        card = parse_contract("card-spec", (archived / "card-spec.json").read_bytes())
        layout = parse_contract("layout-spec", (archived / "layout-spec.json").read_bytes())
        assert isinstance(card, CardSpec) and isinstance(layout, LayoutSpec)
        card.sizes = ["2x2"]
        for info in card.information:
            info.required_in = [size for size in info.required_in if size == "2x2"]
        card.style.theme = "cool_light"
        card.style.accent = "#1F5FAF"
        layout.theme = card.style.theme
        layout.variants = [v for v in layout.variants if v.size == "2x2"]
        card_path = out / scenario / "card-spec.json"
        card_path.parent.mkdir()
        raw_card = serialize_contract(card)
        card_path.write_bytes(raw_card)
        layout.card_spec_ref = layout.card_spec_ref.model_copy(
            update={
                "sha256": hashlib.sha256(raw_card).hexdigest(),
            }
        )
        baseline = write_snapshot(out / scenario / "before", card_path, layout)
        proposal, role = focus_layout(card, layout, targets, field)
        assert role == "hero"
        snapshot = write_snapshot(out / scenario / "after", card_path, proposal, compact_focus=True)
        assert (snapshot.path / "entry/src/main/ets/widget/pages/WidgetCard.ets").read_text().count(
            ".fontSize(22)"
        ) == 1
        assert baseline.manifest != snapshot.manifest
        report = await HvigorBuildRunner(verify_snapshot).build(
            snapshot,
            config,
            RunContext(f"focus_{scenario}", out / scenario / "after/build"),
        )
        (out / scenario / "after/build-report.json").write_text(report.model_dump_json(indent=2))
        summary[scenario] = {
            "focusField": field,
            "focusRole": role,
            "fontFp": 22,
            "data": card.data.sample,
            "buildStatus": report.status,
        }
        print(scenario, report.status, report.exit_code, flush=True)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    return 0 if all(case["buildStatus"] == "PASS" for case in summary.values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build the isolated 2×2 focus experiments")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--deveco-contents", required=True, type=Path)
    parser.add_argument("--sdk-root", required=True, type=Path)
    args = parser.parse_args()
    raise SystemExit(
        asyncio.run(run(args.output, ToolchainConfig(args.deveco_contents, args.sdk_root)))
    )
