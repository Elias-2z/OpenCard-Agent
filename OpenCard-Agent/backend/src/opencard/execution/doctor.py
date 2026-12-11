"""Read-only preflight for the locked build baseline, not a build or model test."""

import argparse
import os
import platform
import sys
from pathlib import Path
from typing import Literal

from opencard.contracts.base import Contract, Issue
from opencard.contracts.internal import ToolchainConfig, ToolchainProbe, make_issue
from opencard.generation import verify_snapshot

from .hvigor import HvigorBuildRunner


class EnvironmentReport(Contract):
    kind: Literal["workflow_environment_probe"] = "workflow_environment_probe"
    probe_version: Literal[1] = 1
    scope: Literal["locked_source_build_prerequisites"] = "locked_source_build_prerequisites"
    status: Literal["PASS", "BLOCKED"]
    host: dict[str, str]
    toolchain: ToolchainProbe
    model_key_status: Literal["NOT_CHECKED", "PRESENT", "MISSING"]
    issues: list[Issue]
    build_status: Literal["NOT_RUN"] = "NOT_RUN"
    model_request_status: Literal["NOT_RUN"] = "NOT_RUN"
    preview_status: Literal["NOT_RUN"] = "NOT_RUN"
    device_status: Literal["NOT_RUN"] = "NOT_RUN"


def inspect_environment(
    config: ToolchainConfig, *, require_model_key: bool = False
) -> EnvironmentReport:
    # The build runner remains the single authority for its pinned SDK/runtime checks.
    toolchain = HvigorBuildRunner(verify_snapshot).probe(config)
    issues = list(toolchain.issues)
    if not (3, 11) <= sys.version_info[:2] < (3, 13):
        issues.append(
            make_issue(
                "PYTHON_VERSION_UNSUPPORTED",
                "/environment/python",
                "Python 3.11 or 3.12 is required",
                owner="user",
            )
        )
    key_status: Literal["NOT_CHECKED", "PRESENT", "MISSING"] = "NOT_CHECKED"
    if require_model_key:
        # Match the adapter's nonblank rule without constructing any model client.
        key_status = "PRESENT" if os.environ.get("DEEPSEEK_API_KEY", "").strip() else "MISSING"
        if key_status == "MISSING":
            issues.append(
                make_issue(
                    "MISSING_API_KEY",
                    "/environment/model",
                    "Configure DEEPSEEK_API_KEY in the execution process",
                    owner="user",
                )
            )
    return EnvironmentReport(
        status="PASS" if toolchain.available and not issues else "BLOCKED",
        host={
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        toolchain=toolchain,
        model_key_status=key_status,
        issues=issues,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check locked build prerequisites without building"
    )
    parser.add_argument("--deveco-contents", type=Path, required=True)
    parser.add_argument("--sdk-root", type=Path, required=True)
    parser.add_argument(
        "--require-model-key",
        action="store_true",
        help="Also require nonblank DEEPSEEK_API_KEY; no API call or authentication check",
    )
    args = parser.parse_args()
    report = inspect_environment(
        ToolchainConfig(args.deveco_contents, args.sdk_root),
        require_model_key=args.require_model_key,
    )
    print(report.model_dump_json(by_alias=True, indent=2))
    return 0 if report.status == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
