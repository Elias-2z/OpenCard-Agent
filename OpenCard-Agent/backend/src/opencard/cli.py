import argparse
import json
from pathlib import Path

from opencard.contracts import parse_contract


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate an OpenCard JSON contract offline")
    parser.add_argument("kind")
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        parse_contract(args.kind, args.file.read_bytes())
    except (ValueError, OSError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps({"status": "PASS", "scope": "contract structure only"}))
    return 0
