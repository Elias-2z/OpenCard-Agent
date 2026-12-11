"""A bounded real build in a fresh workspace, leaving source snapshots untouched."""

import asyncio
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from opencard.contracts import serialize_contract
from opencard.contracts.base import Issue, Status
from opencard.contracts.internal import (
    BuildObservation,
    PortError,
    RunContext,
    ToolchainConfig,
    ToolchainProbe,
    WorkspaceSnapshot,
    make_issue,
)

from .package import verify_hap
from .process import LocalProcessRunner, windows_job_available
from .types import ProcessRunner


def _issue(code: str, message: str) -> Issue:
    return make_issue(code, "/build", message, owner="orchestrator")


def _tool_environment() -> dict[str, str]:
    env = dict(os.environ)
    for key in (
        "NODE_OPTIONS",
        "NODE_PATH",
        "JAVA_TOOL_OPTIONS",
        "JDK_JAVA_OPTIONS",
        "DEEPSEEK_API_KEY",
    ):
        env.pop(key, None)
    return env


def _runtime_paths(contents: Path) -> tuple[Path, Path]:
    if sys.platform == "win32":
        node_dir = contents / "tools/node"
        node = node_dir / "node.exe"
        alternate_node = node_dir / "bin/node.exe"
        if not node.is_file() and alternate_node.is_file():
            node = alternate_node
        return node, contents / "jbr/bin/java.exe"
    return contents / "tools/node/bin/node", contents / "jbr/Contents/Home/bin/java"


class HvigorBuildRunner:
    def __init__(
        self, verify: Callable[[WorkspaceSnapshot], None], process: ProcessRunner | None = None
    ) -> None:
        self.verify = verify
        self.process = process if process is not None else LocalProcessRunner()

    def probe(self, config: ToolchainConfig) -> ToolchainProbe:
        issues: list[Issue] = []
        versions: dict[str, str] = {}
        if sys.platform == "win32":
            if not windows_job_available(_tool_environment()):
                issues.append(
                    _issue("WINDOWS_JOB_UNAVAILABLE", "Cannot manage a Windows build process tree")
                )
        elif os.name != "posix":
            issues.append(_issue("UNSUPPORTED_PLATFORM", "Local process groups require POSIX"))
        if not math.isfinite(config.timeout_seconds) or not 0 < config.timeout_seconds <= 180:
            issues.append(_issue("INVALID_TIMEOUT", "Build timeout must be in (0, 180] seconds"))
        for component in ("ets", "js", "native", "previewer", "toolchains"):
            try:
                data = json.loads(
                    (config.sdk_root / "20" / component / "oh-uni-package.json").read_text()
                )
                if (str(data["apiVersion"]), data["version"], data["releaseType"]) != (
                    "20",
                    "6.0.0.47",
                    "Beta1",
                ):
                    raise ValueError("SDK version mismatch")
                versions[component] = data["version"]
            except (OSError, ValueError, KeyError, TypeError):
                issues.append(
                    _issue("SDK_MISSING_OR_MISMATCH", "SDK component unavailable: " + component)
                )
        contents = config.deveco_contents.resolve()
        node, java = _runtime_paths(contents)
        tools = [
            (node, ["--version"], "v18.20.1", "node"),
            (java, ["-version"], "21.0.8", "java"),
        ]
        for executable, args, expected, label in tools:
            try:
                result = subprocess.run(
                    [str(executable), *args],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    env=_tool_environment(),
                )
                output = result.stdout + result.stderr
                match = re.search(r'version "([^"\n]+)"', output)
                observed = output.strip() if label == "node" else (match.group(1) if match else "")
                if result.returncode != 0 or observed != expected:
                    raise ValueError("Runtime version mismatch")
                versions[label] = expected
            except (OSError, ValueError, subprocess.TimeoutExpired):
                issues.append(_issue("TOOL_UNAVAILABLE", "Missing or mismatched " + label))
        try:
            package = json.loads((contents / "tools/hvigor/hvigor/package.json").read_text())
            if (
                package["version"] != "6.23.7"
                or not (contents / "tools/hvigor/bin/hvigorw.js").is_file()
            ):
                raise ValueError("Hvigor version mismatch")
            versions["hvigor"] = package["version"]
        except (OSError, ValueError, KeyError, TypeError):
            issues.append(_issue("TOOL_UNAVAILABLE", "Missing or mismatched Hvigor"))
        return ToolchainProbe(available=not issues, versions=versions, issues=issues)

    async def build(
        self, snapshot: WorkspaceSnapshot, config: ToolchainConfig, run: RunContext
    ) -> BuildObservation:
        if re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", run.run_id) is None:
            raise PortError("INVALID_RUN_ID", "Invalid run identity")
        target = run.output_dir.absolute()
        if target.exists() or target.is_symlink():
            raise PortError("OUTPUT_EXISTS", "Run directory must be new")
        source = snapshot.path.resolve()
        target = target.resolve()
        if target.is_relative_to(source) or source.is_relative_to(target):
            raise PortError("UNSAFE_PATH", "Run directory must be separate from source snapshot")
        target.mkdir(parents=True)
        workspace = target / "workspace"
        log = target / "build.log"
        log.write_text("OpenCard isolated Hvigor build\n", encoding="utf-8")
        started_at = datetime.now(UTC).isoformat()
        started = time.monotonic()
        status: Status = "BLOCKED"
        executed = False
        exit_code = None
        hap = None
        hap_digest = None
        issues: list[Issue] = []
        versions: dict[str, str] = {}
        contents = config.deveco_contents.resolve()
        node, java = _runtime_paths(contents)
        command = [
            str(node),
            str(contents / "tools/hvigor/bin/hvigorw.js"),
            "--mode",
            "module",
            "-p",
            "product=default",
            "-p",
            "module=entry@default",
            "-p",
            "buildMode=debug",
            "--no-daemon",
            "--no-incremental",
            "assembleHap",
        ]
        try:
            self.verify(snapshot)
            probe = await asyncio.to_thread(self.probe, config)
            versions = probe.versions
            if not probe.available:
                issues.extend(probe.issues)
            elif run.cancellation and run.cancellation.is_cancelled():
                issues.append(_issue("CANCELLED", "Build cancelled before execution"))
            else:
                timeout = config.timeout_seconds
                if run.deadline_monotonic is not None:
                    timeout = min(timeout, run.deadline_monotonic - time.monotonic())
                if timeout <= 0:
                    issues.append(_issue("BUILD_TIMEOUT", "Request deadline exhausted"))
                else:
                    workspace.mkdir()
                    for file in snapshot.manifest.files:
                        dest = workspace / file.path
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(source / file.path, dest)
                    local_snapshot = WorkspaceSnapshot(workspace, snapshot.manifest)
                    self.verify(local_snapshot)
                    product = json.loads((workspace / "build-profile.json5").read_text())["app"][
                        "products"
                    ]
                    if not product or any(
                        (
                            p.get("runtimeOS"),
                            p.get("compileSdkVersion"),
                            p.get("compatibleSdkVersion"),
                            p.get("targetSdkVersion"),
                        )
                        != ("OpenHarmony", 20, 20, 20)
                        for p in product
                    ):
                        raise PortError(
                            "SDK_TARGET_MISMATCH", "Source target differs from pinned SDK"
                        )
                    (workspace / "local.properties").write_text(
                        "sdk.dir=" + config.sdk_root.resolve().as_posix() + "\n",
                        encoding="utf-8",
                    )
                    env = _tool_environment()
                    env.update(
                        JAVA_HOME=str(java.parent.parent),
                        OHOS_SDK_HOME=str(config.sdk_root.resolve()),
                    )
                    env["PATH"] = os.pathsep.join(
                        [
                            str(node.parent),
                            str(contents / "tools/ohpm/bin"),
                            str(java.parent),
                            env.get("PATH", ""),
                        ]
                    )
                    outcome = await self.process.run(
                        command, workspace, env, log, timeout, run.cancellation
                    )
                    executed, exit_code = outcome.executed, outcome.exit_code
                    if outcome.stop_reason or not outcome.executed:
                        issues.append(
                            _issue(
                                outcome.stop_reason or "TOOL_START_FAILED",
                                "Build did not complete normally",
                            )
                        )
                    elif exit_code != 0:
                        status = "FAIL"
                        issues.append(_issue("BUILD_FAILED", "Hvigor returned a nonzero exit code"))
                    else:
                        status = "FAIL"
                        self.verify(local_snapshot)
                        candidate = (
                            workspace
                            / "entry/build/default/outputs/default/entry-default-unsigned.hap"
                        )
                        verify_hap(candidate, workspace)
                        hap, hap_digest = (
                            candidate,
                            hashlib.sha256(candidate.read_bytes()).hexdigest(),
                        )
                        status = "PASS"
        except PortError as exc:
            status = "FAIL"
            issues.append(_issue(exc.code, str(exc)))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            status = "FAIL" if executed else "BLOCKED"
            issues.append(_issue("BUILD_IO_OR_CONFIG_ERROR", type(exc).__name__))
        for issue in issues:
            with log.open("a") as stream:
                stream.write(issue.code + ": " + issue.message + "\n")
        observation = BuildObservation(
            run_id=run.run_id,
            status=status,
            compiler_executed=executed,
            toolchain_versions=versions,
            execution_kind=self.process.execution_kind,
            exit_code=exit_code,
            source_manifest_sha256=hashlib.sha256(
                serialize_contract(snapshot.manifest)
            ).hexdigest(),
            started_at=started_at,
            finished_at=datetime.now(UTC).isoformat(),
            duration_ms=int((time.monotonic() - started) * 1000),
            command=command,
            log_path=log,
            log_sha256=hashlib.sha256(log.read_bytes()).hexdigest(),
            workspace=workspace,
            hap_path=hap,
            hap_sha256=hap_digest,
            issues=issues,
        )
        (target / "build-report.json").write_text(observation.model_dump_json(indent=2) + "\n")
        return observation
