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
LONG_BOOK = "深入理解计算机系统与程序设计实践"
LONG_GOAL = "今晚读完第三章并整理读书笔记，再复习上周划线的段落"
SAMPLES = {
    "normal": {},
    "long-book": {"book_title": LONG_BOOK},
    "long-goal": {"session_goal": LONG_GOAL},
    "long-both": {"book_title": LONG_BOOK, "session_goal": LONG_GOAL},
    "invalid-pages": {FIELD: "80/0页"},
}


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


def select_grouping(
    baseline: LayoutSpec, card: CardSpec, targets: DisplayTargets
) -> tuple[LayoutSpec, str | None, bool]:
    grouped = group_reading(baseline, card)
    fields = (FIELD, None) if page_ratio(card.data.sample.get(FIELD)) is not None else (None,)
    for field in fields:
        fitted = propose_text_repair(
            card,
            grouped,
            targets,
            preserve_all_text=True,
            reading_progress_field=field,
            grouped_reading=True,
        )
        if not fitted.issues:
            return fitted.layout, field, True
    fallback = propose_text_repair(card, baseline, targets, preserve_all_text=True)
    if fallback.issues:
        raise ValueError(fallback.issues[0].message)
    return fallback.layout, None, False


def select_pair(
    baseline: LayoutSpec, card: CardSpec, targets: DisplayTargets
) -> tuple[LayoutSpec, str | None, bool, bool]:
    field = FIELD if page_ratio(card.data.sample.get(FIELD)) is not None else None
    trial = propose_text_repair(
        card,
        group_reading(baseline, card),
        targets,
        preserve_all_text=True,
        reading_progress_field=field,
        grouped_reading=True,
        paired_reading=True,
    )
    if not trial.issues:
        return trial.layout, field, True, True
    layout, field, grouped = select_grouping(baseline, card, targets)
    return layout, field, grouped, False


def read_inputs(sample: str) -> tuple[CardSpec, LayoutSpec, DisplayTargets]:
    archive = ROOT / "docs/logs/deepseek-varied-cards-20261117/reading"
    card = parse_contract("card-spec", (archive / "card-spec.json").read_bytes())
    baseline = parse_contract("layout-spec", (archive / "layout-spec.json").read_bytes())
    assert isinstance(card, CardSpec) and isinstance(baseline, LayoutSpec)
    card.sizes = ["4x4"]
    card.intent = "展示书名、静态阅读进度和本次阅读目标"
    card.data.sample.update(SAMPLES[sample])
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
    return card, baseline, DisplayTargets.model_validate_json(json.dumps(raw_targets))


async def run(
    out: Path, config: ToolchainConfig, sample: str = "normal", *, paired: bool = False
) -> int:
    card, baseline, targets = read_inputs(sample)
    control = propose_text_repair(card, baseline, targets, preserve_all_text=True)
    if control.issues:
        raise ValueError(control.issues[0].message)
    candidate, progress_field, grouped = select_grouping(baseline, card, targets)
    control_snapshot = (
        (candidate, progress_field, grouped) if paired else (control.layout, None, False)
    )
    selected_pair = False
    if paired:
        candidate, progress_field, grouped, selected_pair = select_pair(baseline, card, targets)
    out.mkdir()
    card_path = out / "card-spec.json"
    card_path.write_bytes(serialize_contract(card))
    (out / "targets.json").write_text(targets.model_dump_json(by_alias=True, indent=2))
    (out / "presentation.json").write_text(
        json.dumps(
            {
                "sample": sample,
                "grouped": grouped,
                "paired": selected_pair,
                "progressField": progress_field,
            },
            indent=2,
        )
        + "\n"
    )
    snapshots = {
        "before": write_snapshot(
            out / "before",
            card_path,
            control_snapshot[0],
            reading_progress_field=control_snapshot[1],
            grouped_reading=control_snapshot[2],
        ),
        "after": write_snapshot(
            out / "after",
            card_path,
            candidate,
            grouped_reading=grouped,
            paired_reading=selected_pair,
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
    parser.add_argument("--sample", choices=tuple(SAMPLES), default="normal")
    parser.add_argument("--paired", action="store_true")
    args = parser.parse_args()
    raise SystemExit(
        asyncio.run(
            run(
                args.output,
                ToolchainConfig(args.deveco_contents, args.sdk_root),
                args.sample,
                paired=args.paired,
            )
        )
    )
