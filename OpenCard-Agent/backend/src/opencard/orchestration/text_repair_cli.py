"""Propose one bounded text repair; never accepts it or invokes a model."""

import argparse
import hashlib
import json
from pathlib import Path

from opencard.contracts import CardSpec, LayoutSpec, parse_contract, serialize_contract
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import PortError
from opencard.generation.text_repair import propose_text_repair
from opencard.generation.typography import type_context

from .preview_cli import read_bounded, read_model


def main() -> int:
    parser = argparse.ArgumentParser(description="Propose a bounded static text-layout repair")
    for name in ("card", "layout", "targets", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        raw_card = read_bounded(args.card, 2 * 1024 * 1024)
        card = parse_contract("card-spec", raw_card)
        layout = parse_contract("layout-spec", read_bounded(args.layout, 2 * 1024 * 1024))
        assert isinstance(card, CardSpec) and isinstance(layout, LayoutSpec)
        if layout.card_spec_ref.sha256 != hashlib.sha256(raw_card).hexdigest():
            raise ValueError("Layout references another input")
        proposal = propose_text_repair(card, layout, read_model(args.targets, DisplayTargets))
        payload = serialize_contract(proposal.layout)
        parse_contract("layout-spec", payload)
        # Exclusive directory creation preserves existing user files.
        args.output.mkdir(parents=True)
        (args.output / "card.json").write_bytes(raw_card)
        (args.output / "layout.json").write_bytes(payload)
        report = {
            "changedSizes": proposal.changed_sizes,
            "typography": type_context(tuple(card.sizes)),
            "issues": [i.model_dump(by_alias=True) for i in proposal.issues],
            "status": "PARTIAL" if proposal.issues else "PROPOSED",
        }
        (args.output / "proposal.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print(json.dumps(report, ensure_ascii=False))
        return 2 if proposal.issues else 0
    except (OSError, ValueError, PortError) as exc:
        print(json.dumps({"error": getattr(exc, "code", "REPAIR_REJECTED")}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
