"""Summarize a frozen plan and accepted observation references, without execution."""

import argparse
import json
from pathlib import Path

from pydantic import TypeAdapter

from opencard.contracts.adaptation import AdaptationCase
from opencard.contracts.base import ArtifactRef
from opencard.contracts.internal import PortError
from opencard.contracts.io import parse_json

from .adaptation_report import report_registered_cases
from .preview_cli import read_bounded
from .publication import RequestArtifacts


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify accepted adaptation evidence and summarize"
    )
    for name in ("root", "matrix", "observations"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--request-id", required=True)
    args = parser.parse_args()
    try:
        matrix = parse_json(read_bounded(args.matrix, 2 * 1024 * 1024))
        if not isinstance(matrix, dict) or "cases" not in matrix:
            raise ValueError("Matrix needs planned cases")
        cases = TypeAdapter(list[AdaptationCase]).validate_json(json.dumps(matrix["cases"]))
        raw = read_bounded(args.observations, 2 * 1024 * 1024)
        parse_json(raw)
        refs = TypeAdapter(list[ArtifactRef]).validate_json(raw)
        publications = RequestArtifacts(args.root)
        summary = report_registered_cases(
            publications, publications.context(args.task_id, args.request_id), cases, refs
        )
        print(summary.model_dump_json(by_alias=True))
        return 1 if summary.status == "FAIL" else (0 if summary.status == "PASS" else 2)
    except (ValueError, OSError, PortError) as exc:
        print(json.dumps({"error": getattr(exc, "code", "REPORT_REJECTED")}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
