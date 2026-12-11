"""Register an explicitly reviewed manual capture without invoking a model."""

import argparse
import json
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from opencard.contracts import SourceManifest, parse_contract
from opencard.contracts.adaptation import AdaptationCase
from opencard.contracts.internal import PortError, WorkspaceSnapshot
from opencard.contracts.io import parse_json

from .manual_preview import ManualReview, register_manual_preview
from .publication import RequestArtifacts

T = TypeVar("T", bound=BaseModel)


def read_bounded(path: Path, limit: int) -> bytes:
    if path.is_symlink():
        raise ValueError("Capture inputs must be regular files")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Capture file exceeds budget")
    return raw


def read_model(path: Path, model: type[T]) -> T:
    raw = read_bounded(path, 2 * 1024 * 1024)
    parse_json(raw)
    return model.model_validate_json(raw)


def main() -> int:
    parser = argparse.ArgumentParser(description="Register a manual PNG capture and review")
    for name in ("root", "case", "source", "manifest", "input", "screenshot", "review"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--request-id", required=True)
    args = parser.parse_args()
    try:
        case = read_model(args.case, AdaptationCase)
        review = read_model(args.review, ManualReview)
        manifest = parse_contract("source-manifest", read_bounded(args.manifest, 2 * 1024 * 1024))
        assert isinstance(manifest, SourceManifest)
        publications = RequestArtifacts(args.root)
        context = publications.context(args.task_id, args.request_id)
        image, record = register_manual_preview(
            publications,
            context,
            case,
            WorkspaceSnapshot(args.source, manifest),
            read_bounded(args.input, 2 * 1024 * 1024),
            read_bounded(args.screenshot, 8 * 1024 * 1024),
            review,
        )
        print(
            json.dumps(
                {
                    "screenshot": image.model_dump(by_alias=True),
                    "observation": record.model_dump(by_alias=True),
                },
                ensure_ascii=False,
            )
        )
        return 0
    except (ValueError, OSError, PortError) as exc:
        print(json.dumps({"error": getattr(exc, "code", "CAPTURE_REJECTED")}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
