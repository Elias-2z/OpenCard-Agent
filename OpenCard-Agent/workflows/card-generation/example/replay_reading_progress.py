"""Build a 2x4 reading card with a native page progress bar, using archived data."""

import argparse
import asyncio
import json
from pathlib import Path

from replay_focus import ROOT, write_snapshot

from opencard.contracts import CardSpec, LayoutSpec, parse_contract
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import RunContext, ToolchainConfig
from opencard.execution import HvigorBuildRunner
from opencard.generation import verify_snapshot
from opencard.generation.static import UI
from opencard.generation.text_repair import propose_text_repair


async def run(out: Path, config: ToolchainConfig) -> int:
    archive = ROOT / "docs/logs/two-zone-2x4-ab"
    card_path = archive / "reading/card-spec.json"
    card = parse_contract("card-spec", card_path.read_bytes())
    baseline = parse_contract(
        "layout-spec", (archive / "reading/after/layout-spec.json").read_bytes()
    )
    assert isinstance(card, CardSpec) and isinstance(baseline, LayoutSpec)
    raw_targets = json.loads(
        (ROOT / "backend/examples/display-targets-three-sizes.json").read_text()
    )
    raw_targets["sizes"] = ["2x4"]
    raw_targets["profiles"] = [p for p in raw_targets["profiles"] if p["size"] == "2x4"]
    targets = DisplayTargets.model_validate_json(json.dumps(raw_targets))
    proposal = propose_text_repair(
        card,
        baseline,
        targets,
        compact_focus=True,
        two_zone=True,
        reading_progress_field="reading_progress",
    )
    out.mkdir()
    (out / "targets.json").write_text(targets.model_dump_json(by_alias=True, indent=2))
    reading = out / "reading"
    reading.mkdir()
    before = write_snapshot(
        reading / "before", card_path, baseline, compact_focus=True, two_zone=True
    )
    after = write_snapshot(
        reading / "after",
        card_path,
        proposal.layout if not proposal.issues else baseline,
        compact_focus=True,
        two_zone=True,
        reading_progress_field="reading_progress" if not proposal.issues else None,
    )
    bar_emitted = "Progress({" in (reading / "after/source" / UI).read_text()
    if not bar_emitted:
        assert before.manifest == after.manifest
    report = await HvigorBuildRunner(verify_snapshot).build(
        after, config, RunContext("reading_progress", reading / "after/build")
    )
    (reading / "after/build-report.json").write_text(report.model_dump_json(indent=2))
    (out / "summary.json").write_text(
        json.dumps(
            {
                "status": report.status,
                "barEmitted": bar_emitted,
                "capacityIssues": [issue.message for issue in proposal.issues],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
    print(report.status, report.exit_code, "bar_emitted", bar_emitted, flush=True)
    return 0 if report.status == "PASS" and bar_emitted else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("output", "deveco-contents", "sdk-root"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    raise SystemExit(
        asyncio.run(run(args.output, ToolchainConfig(args.deveco_contents, args.sdk_root)))
    )
