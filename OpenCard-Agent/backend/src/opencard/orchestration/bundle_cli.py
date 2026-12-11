"""Offline integrity inspection; never constructs a task service or model client."""

import argparse
import json
from pathlib import Path
from zipfile import BadZipFile

from .bundle import verify_bundle


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify copied workflow bundle integrity offline")
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    try:
        bundle = verify_bundle(args.bundle)
        print(
            json.dumps(
                {
                    "integrity": "PASS",
                    "verificationScope": bundle.verification_scope,
                    "requestId": bundle.task.request_id,
                    "taskState": bundle.task.state,
                    "checks": [c.model_dump(by_alias=True) for c in bundle.task.checks],
                    "artifacts": len(bundle.artifacts),
                    "previewSummaries": [
                        r.summary.model_dump(by_alias=True) for r in bundle.preview_reports
                    ],
                }
            )
        )
        return 0
    except (ValueError, OSError, BadZipFile, RuntimeError, NotImplementedError):
        # Never disclose provider content, credentials or arbitrary archive paths.
        print(json.dumps({"integrity": "FAIL", "error": {"code": "BUNDLE_INVALID"}}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
