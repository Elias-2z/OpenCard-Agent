"""Local composition root for a fixed-spec generation + actual build workflow."""

import argparse
import asyncio
from pathlib import Path

from opencard.contracts import serialize_contract
from opencard.contracts.internal import BuildObservation, PortError, RunContext, ToolchainConfig
from opencard.execution import HvigorBuildRunner
from opencard.generation import generate_project, verify_snapshot


async def generate_and_build(
    card: Path,
    layout: Path,
    template: Path,
    template_manifest: Path,
    output: Path,
    config: ToolchainConfig,
) -> BuildObservation:
    if output.exists() or output.is_symlink():
        raise PortError("OUTPUT_EXISTS", "Pipeline output must be new")
    root = output.resolve()
    base = template.resolve()
    if root.is_relative_to(base) or base.is_relative_to(root):
        raise PortError("UNSAFE_PATH", "Pipeline output must be separate from template")
    root.mkdir(parents=True)
    snapshot = generate_project(card, layout, template, template_manifest, root / "source")
    (root / "source-manifest.json").write_bytes(serialize_contract(snapshot.manifest))
    return await HvigorBuildRunner(verify_snapshot).build(
        snapshot, config, RunContext("generated_build", root / "build")
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate and really build a static OpenHarmony card"
    )
    for name in (
        "card",
        "layout",
        "template",
        "template-manifest",
        "output",
        "deveco-contents",
        "sdk-root",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=180)
    args = parser.parse_args()
    try:
        observation = asyncio.run(
            generate_and_build(
                args.card,
                args.layout,
                args.template,
                args.template_manifest,
                args.output,
                ToolchainConfig(args.deveco_contents, args.sdk_root, args.timeout),
            )
        )
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(2, str(exc) + "\n")
    print(observation.model_dump_json(indent=2))
    return {"PASS": 0, "FAIL": 1, "BLOCKED": 2, "NOT_RUN": 2}[observation.status]


if __name__ == "__main__":
    raise SystemExit(main())
