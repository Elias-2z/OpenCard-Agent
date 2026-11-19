"""Compile two bounded 2x4 text-column candidates from archived card data."""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path

from replay_focus import ROOT, write_snapshot

from opencard.contracts import CardSpec, LayoutSpec, parse_contract, serialize_contract
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import RunContext, ToolchainConfig
from opencard.contracts.layout import Column, FieldText, LiteralText, NodeStyle, Row, Text
from opencard.execution import HvigorBuildRunner
from opencard.generation import verify_snapshot
from opencard.generation.text_repair import propose_text_repair

CASES = {
    "meeting": ("meeting_topic", "meeting_time", "开始时间", "meeting_location", "地点"),
    "reading": ("book_title", "reading_progress", "阅读进度", "session_goal", "本次目标"),
}


def caption(node_id: str, text: str) -> Text:
    return Text(
        id=node_id,
        type="text",
        value=LiteralText(literal=text),
        max_lines=1,
        overflow="ellipsis",
        style=NodeStyle(role="caption", color="secondary_text"),
    )


def fit_two_zone(card, original, targets, fields):
    main, focus, focus_label, detail, detail_label = fields
    layout = original.model_copy(deep=True)
    variant = layout.variants[0]
    assert isinstance(variant.root, Column)
    bound = {
        node.value.field: node
        for node in variant.root.children
        if isinstance(node, Text) and isinstance(node.value, FieldText)
    }
    bound[main].style = NodeStyle(role="title")
    bound[focus].style = NodeStyle(role="hero", color="accent")
    bound[detail].style = NodeStyle(role="body")
    for node in bound.values():
        node.max_lines = 1
    variant.root = Row(
        id="two_zone_root",
        type="row",
        gap="lg",
        children=[
            Column(
                id="two_zone_left",
                type="column",
                gap="md",
                children=[caption("two_zone_heading", card.title), bound[main]],
            ),
            Column(
                id="two_zone_right",
                type="column",
                gap="sm",
                children=[
                    caption("two_zone_focus_label", focus_label),
                    bound[focus],
                    caption("two_zone_detail_label", detail_label),
                    bound[detail],
                ],
            ),
        ],
    )
    proposed = propose_text_repair(card, layout, targets, compact_focus=True, two_zone=True)
    if proposed.issues:
        raise ValueError(f"Two-zone capacity estimate rejected: {proposed.issues[0].message}")
    accepted = proposed.layout
    focus_node = accepted.variants[0].root.children[1].children[1]
    assert focus_node.max_lines == 1
    return accepted.model_copy(update={"revision": original.revision + 1})


async def run(out, config):
    out.mkdir()
    raw_targets = json.loads(
        (ROOT / "backend/examples/display-targets-three-sizes.json").read_text()
    )
    raw_targets["sizes"] = ["2x4"]
    raw_targets["profiles"] = [p for p in raw_targets["profiles"] if p["size"] == "2x4"]
    targets = DisplayTargets.model_validate_json(json.dumps(raw_targets))
    (out / "targets.json").write_text(targets.model_dump_json(by_alias=True, indent=2))
    summary = {}
    for scenario, fields in CASES.items():
        archived = ROOT / "docs/logs/deepseek-varied-cards-20261117" / scenario
        card = parse_contract("card-spec", (archived / "card-spec.json").read_bytes())
        layout = parse_contract("layout-spec", (archived / "layout-spec.json").read_bytes())
        assert isinstance(card, CardSpec) and isinstance(layout, LayoutSpec)
        card.sizes = ["2x4"]
        for info in card.information:
            info.required_in = [size for size in info.required_in if size == "2x4"]
        card.style.theme = "cool_light"
        card.style.accent = "#1F5FAF"
        layout.theme = card.style.theme
        layout.variants = [v for v in layout.variants if v.size == "2x4"]
        raw = serialize_contract(card)
        card_path = out / scenario / "card-spec.json"
        card_path.parent.mkdir()
        card_path.write_bytes(raw)
        layout.card_spec_ref = layout.card_spec_ref.model_copy(
            update={"sha256": hashlib.sha256(raw).hexdigest()}
        )
        write_snapshot(out / scenario / "before", card_path, layout)
        candidate = fit_two_zone(card, layout, targets, fields)
        snapshot = write_snapshot(
            out / scenario / "after", card_path, candidate, compact_focus=True, two_zone=True
        )
        report = await HvigorBuildRunner(verify_snapshot).build(
            snapshot, config, RunContext(f"zones_{scenario}", out / scenario / "after/build")
        )
        (out / scenario / "after/build-report.json").write_text(report.model_dump_json(indent=2))
        summary[scenario] = {"status": report.status, "data": card.data.sample}
        print(scenario, report.status, report.exit_code, flush=True)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    return 0 if all(case["status"] == "PASS" for case in summary.values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("output", "deveco-contents", "sdk-root"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    raise SystemExit(
        asyncio.run(run(args.output, ToolchainConfig(args.deveco_contents, args.sdk_root)))
    )
