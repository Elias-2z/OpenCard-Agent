import argparse
from pathlib import Path

from opencard.contracts import serialize_contract

from .static import generate_project


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a static OpenHarmony 2x2 project")
    parser.add_argument("--card", type=Path, required=True)
    parser.add_argument("--layout", type=Path, required=True)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--template-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        snapshot = generate_project(
            args.card, args.layout, args.template, args.template_manifest, args.output
        )
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(1, str(exc) + "\n")
    print(serialize_contract(snapshot.manifest).decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
