"""Build a 4x4 reading card and its ungrouped control from one static dataset."""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path

from replay_focus import ROOT, write_snapshot
from replay_two_zone import caption

from opencard.contracts import CardSpec, LayoutSpec, parse_contract, serialize_contract
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import RunContext, ToolchainConfig
from opencard.contracts.layout import Column, FieldText, LiteralText, NodeStyle, Text
from opencard.execution import HvigorBuildRunner
from opencard.generation import verify_snapshot
from opencard.generation.reading_progress import page_ratio
from opencard.generation.text_repair import propose_text_repair

FIELD = "reading_progress"


def group_reading(baseline: LayoutSpec, card: CardSpec) -> LayoutSpec:
    result = baseline.model_copy(deep=True)
    root = result.variants[0].root
    assert isinstance(root, Column)
    all_text = [node for node in root.children if isinstance(node, Text)]
    heading = next(
        node
        for node in all_text
        if isinstance(node.value, LiteralText) and node.value.literal == card.title
    )
    fields = {node.value.field: node for node in all_text if isinstance(node.value, FieldText)}
    title, progress, goal = (fields["book_title"], fields[FIELD], fields["session_goal"])
    heading.style = NodeStyle(role="caption", color="secondary_text")
    title.style = NodeStyle(role="title")
    progress.style = NodeStyle(role="hero", color="accent")
    goal.style = NodeStyle(role="body")
    root.gap = "lg"
    root.children = [
        Column(id="reading_header_4x4", type="column", gap="sm", children=[heading, title]),
        Column(
            id="reading_progress_4x4",
            type="column",
            gap="md",
            children=[caption("reading_progress_label_4x4", "阅读进度"), progress],
        ),
        Column(
            id="reading_goal_4x4",
            type="column",
            gap="sm",
            children=[caption("reading_goal_label_4x4", "本次目标"), goal],
        ),
    ]
    result.revision += 1
    return result


async def run(out: Path, config: ToolchainConfig) -> int:
    archive = ROOT / "docs/logs/deepseek-varied-cards-20261117/reading"
    card = parse_contract("card-spec", (archive / "card-spec.json").read_bytes())
    baseline = parse_contract("layout-spec", (archive / "layout-spec.json").read_bytes())
    assert isinstance(card, CardSpec) and isinstance(baseline, LayoutSpec)
    card.sizes = ["4x4"]
    card.intent = "展示书名、静态阅读进度和本次阅读目标"
    for information in card.information:
        information.required_in = [size for size in information.required_in if size == "4x4"]
    baseline.variants = [variant for variant in baseline.variants if variant.size == "4x4"]
    raw_card = serialize_contract(card)
    baseline.card_spec_ref = baseline.card_spec_ref.model_copy(
        update={"sha256": hashlib.sha256(raw_card).hexdigest()}
    )
    raw_targets = json.loads(
        (ROOT / "backend/examples/display-targets-three-sizes.json").read_text()
    )
    raw_targets["sizes"] = ["4x4"]
    raw_targets["profiles"] = [p for p in raw_targets["profiles"] if p["size"] == "4x4"]
    targets = DisplayTargets.model_validate_json(json.dumps(raw_targets))
    progress_field = FIELD if page_ratio(card.data.sample.get(FIELD)) is not None else None
    proposal = propose_text_repair(
        card,
        group_reading(baseline, card),
        targets,
        preserve_all_text=True,
        reading_progress_field=progress_field,
        grouped_reading=True,
    )
    if proposal.issues:
        raise ValueError(proposal.issues[0].message)
    out.mkdir()
    card_path = out / "card-spec.json"
    card_path.write_bytes(raw_card)
    (out / "targets.json").write_text(targets.model_dump_json(by_alias=True, indent=2))
    snapshots = {
        "before": write_snapshot(out / "before", card_path, baseline),
        "after": write_snapshot(
            out / "after",
            card_path,
            proposal.layout,
            grouped_reading=True,
            reading_progress_field=progress_field,
        ),
    }
    results = {}
    for name, snapshot in snapshots.items():
        report = await HvigorBuildRunner(verify_snapshot).build(
            snapshot, config, RunContext(f"reading_4x4_{name}", out / name / "build")
        )
        (out / name / "build-report.json").write_text(report.model_dump_json(indent=2))
        results[name] = report.status
        print(name, report.status, report.exit_code, flush=True)
    (out / "summary.json").write_text(json.dumps(results, indent=2) + "\n")
    return 0 if all(status == "PASS" for status in results.values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("output", "deveco-contents", "sdk-root"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    raise SystemExit(
        asyncio.run(run(args.output, ToolchainConfig(args.deveco_contents, args.sdk_root)))
    )
