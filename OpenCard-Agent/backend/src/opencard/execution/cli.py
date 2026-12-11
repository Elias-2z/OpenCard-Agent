"""Composition entry point: source verifier + local runner, no fake adapters."""

import argparse
import asyncio
from pathlib import Path

from opencard.contracts import parse_contract
from opencard.contracts.artifacts import SourceManifest
from opencard.contracts.internal import RunContext, ToolchainConfig, WorkspaceSnapshot
from opencard.generation import verify_snapshot

from .hvigor import HvigorBuildRunner


def main() -> int:
    parser = argparse.ArgumentParser(description="Build an OpenCard snapshot in a new workspace")
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--run-output", type=Path, required=True)
    parser.add_argument("--deveco-contents", type=Path, required=True)
    parser.add_argument("--sdk-root", type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=180)
    args = parser.parse_args()
    try:
        manifest = parse_contract("source-manifest", args.manifest.read_bytes())
        assert isinstance(manifest, SourceManifest)
        observation = asyncio.run(
            HvigorBuildRunner(verify_snapshot).build(
                WorkspaceSnapshot(args.project, manifest),
                ToolchainConfig(args.deveco_contents, args.sdk_root, args.timeout),
                RunContext("build_cli", args.run_output),
            )
        )
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(2, str(exc) + "\n")
    print(observation.model_dump_json(indent=2))
    return {"PASS": 0, "FAIL": 1, "BLOCKED": 2, "NOT_RUN": 2}[observation.status]


if __name__ == "__main__":
    raise SystemExit(main())
