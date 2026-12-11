"""Prepare an offline preview matrix; no build or model calls."""

import argparse
import json
from pathlib import Path

from pydantic import TypeAdapter

from opencard.contracts.base import Contract
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import PortError
from opencard.contracts.io import parse_json

from .adaptation_suite import prepare_suite
from .preview_cli import read_bounded, read_model


class ScenarioInput(Contract):
    card: str
    layout: str


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare source-bound adaptation cases")
    for name in ("inputs", "targets", "template", "template-manifest", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    try:
        raw = read_bounded(args.inputs, 2 * 1024 * 1024)
        parse_json(raw)
        configs = TypeAdapter(dict[str, ScenarioInput]).validate_json(raw)
        targets = read_model(args.targets, DisplayTargets)
        inputs = {
            key: (args.inputs.parent / value.card, args.inputs.parent / value.layout)
            for key, value in configs.items()
        }
        cases = prepare_suite(inputs, targets, args.template, args.template_manifest, args.output)
        print(
            json.dumps(
                {
                    "planned": len(cases),
                    "status": "NOT_RUN",
                    "matrix": str(args.output / "matrix.json"),
                }
            )
        )
        return 0
    except (OSError, ValueError, PortError) as exc:
        print(json.dumps({"error": getattr(exc, "code", "SUITE_REJECTED")}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
