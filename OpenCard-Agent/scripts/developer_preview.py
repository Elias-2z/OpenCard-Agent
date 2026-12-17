"""Collect task-bound API20 SDK captures for developer-interface acceptance only.

No model calls, UI controller, emulator, or automatic visual PASS.
Use the existing manual registration/link APIs for subsequent explicit review.
"""

import argparse
import asyncio
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

from opencard.contracts import SourceManifest, serialize_contract
from opencard.contracts.adaptation import AdaptationCase
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import RunContext, ToolchainConfig, WorkspaceSnapshot
from opencard.contracts.preview_link import PreviewSelection
from opencard.execution.hvigor import HvigorBuildRunner
from opencard.execution.sdk_capture import capture
from opencard.generation import verify_snapshot
from opencard.generation.preview import seed_preview_snapshot
from opencard.orchestration.bundle import export_bundle, verify_bundle
from opencard.orchestration.manual_preview import ManualReview, register_manual_preview
from opencard.orchestration.publication import RequestArtifacts
from opencard.orchestration.service import LocalTaskService


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("project-root", "task-root", "output", "deveco-contents", "sdk-root"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--request-id", required=True)
    args = parser.parse_args()
    project, output = args.project_root.resolve(), args.output.resolve()

    def no_model():
        raise RuntimeError("Capture acceptance must never call a model")

    config = ToolchainConfig(args.deveco_contents, args.sdk_root)
    service = LocalTaskService(
        args.task_root,
        profile=project / "backend/examples/profile-static-three-sizes.json",
        template=project / "examples/baseline-card",
        template_manifest=project / "schemas/examples/v0.1/source-manifest.json",
        client_factory=no_model,
        config=config,
    )
    view = service.get(args.request_id)
    if view.state != "COMPLETED" or not any(
        c.check_id == "build" and c.status == "PASS" for c in view.checks
    ):
        raise ValueError("A completed real-build task is required")
    manifest = SourceManifest.model_validate_json(
        service.read_artifact(view.request_id, "source_manifest")
    )
    source = WorkspaceSnapshot(
        service.root / "requests" / view.request_id / "flow/source", manifest
    )
    verify_snapshot(source)
    raw = service.read_artifact(view.request_id, "card_spec")
    inputs = json.loads(service.read_artifact(view.request_id, "user_input"))
    targets = DisplayTargets.model_validate_json(json.dumps(inputs["displayTargets"]))
    if len(targets.data_case_ids) != 1:
        raise ValueError("One exact production data case is required")
    # Keep all mutable capture/build output separate from the task and project.
    for protected in (project, service.root, source.path):
        if output.is_relative_to(
            protected.resolve()
        ) or protected.resolve().is_relative_to(output):
            raise ValueError("Capture output must be separate")
    output.mkdir(exist_ok=False)
    (output / "before-task.json").write_text(
        view.model_dump_json(by_alias=True, indent=2)
    )
    pub = RequestArtifacts(output / "registry")
    ctx = pub.context("developer_capture", view.request_id)
    criteria = pub.publish(
        ctx,
        "raw_log",
        (
            b"Review this exact snapshot, input and viewport only. Check required labels, "
            b"values, units, trend order, all plotted points, clipping, overlap and legibility. "
            b"Capture does not certify visual quality. Identify an assistant review explicitly; "
            b"it is not independent human approval. Other data/fonts/devices remain untested."
        ),
    )
    state = {
        "requestId": view.request_id,
        "criteriaRef": criteria.model_dump(by_alias=True),
        "items": [],
        "complete": False,
    }

    def save():
        (output / "capture-state.json").write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    snapshots, builds = {}, {}
    deadline = time.monotonic() + 600
    for index, target in enumerate(targets.profiles):
        size = target.size
        if size not in snapshots:
            snapshots[size] = seed_preview_snapshot(
                source,
                size,
                output / ("source-" + size),
                component_preview=True,
                seed_size=len(targets.sizes) > 1,
            )
        snapshot = snapshots[size]
        (output / ("manifest-" + size + ".json")).write_bytes(
            serialize_contract(snapshot.manifest)
        )
        case = AdaptationCase(
            case_id=f"developer-{index}",
            target=target,
            data_case_id=targets.data_case_ids[0],
            source_sha256=hashlib.sha256(
                serialize_contract(snapshot.manifest)
            ).hexdigest(),
            input_sha256=hashlib.sha256(raw).hexdigest(),
        )
        row = {"case": case.model_dump(by_alias=True), "state": "NOT_RUN"}
        state["items"].append(row)
        save()
        try:
            if size not in builds:
                builds[size] = asyncio.run(
                    HvigorBuildRunner(verify_snapshot).build(
                        snapshot,
                        config,
                        RunContext(
                            "capture_" + size,
                            output / ("build-" + size),
                            deadline_monotonic=deadline,
                        ),
                    )
                )
            build = builds[size]
            if build.status != "PASS" or build.hap_path is None:
                raise ValueError("Controlled preview build did not pass")
            image = capture(
                build.hap_path,
                target,
                config,
                output / f"capture-{index}",
                seconds=max(0.1, min(120, deadline - time.monotonic())),
            )
            captured = datetime.now(UTC).isoformat()
            _, observation = register_manual_preview(
                pub,
                ctx,
                case,
                snapshot,
                raw,
                image,
                ManualReview(
                    renderer="OpenHarmony API20 SDK Previewer hidden image stream",
                    reviewer="Codex capture operator; visual review pending",
                    captured_at=captured,
                    visual_status="NOT_RUN",
                    note="Real SDK LoadDocument frame; exact vp/dpi160 checked. "
                    "No visual or human PASS is inferred from capture.",
                ),
            )
            row.update(
                state="CAPTURED",
                capturedAt=captured,
                observation=observation.model_dump(by_alias=True),
                image=f"capture-{index}/capture.png",
                imageSha256=hashlib.sha256(image).hexdigest(),
            )
        except Exception as exc:
            row.update(state="FAILED", error=getattr(exc, "code", type(exc).__name__))
            save()
            raise
        save()
        print(
            json.dumps(
                {
                    "requestId": view.request_id,
                    "size": size,
                    "profile": target.profile_id,
                    "state": row["state"],
                }
            ),
            flush=True,
        )
    selection = PreviewSelection(
        evidence_task_id=ctx.task_id,
        evidence_request_id=ctx.request_id,
        criteria_ref=criteria,
        observations=[row["observation"] for row in state["items"]],
    )
    ref = service.attach_preview(view.request_id, pub.root, selection)
    state["attachment"] = ref.model_dump(by_alias=True)
    state["complete"] = True
    save()
    (output / "selection.json").write_text(
        selection.model_dump_json(by_alias=True, indent=2)
    )
    after = service.get(view.request_id)
    assert (
        after.checks == view.checks
        and after.model_calls_reserved == view.model_calls_reserved
    )
    (output / "after-task.json").write_text(
        after.model_dump_json(by_alias=True, indent=2)
    )
    export_bundle(service, view.request_id, output / "evidence-captured.zip")
    verify_bundle(output / "evidence-captured.zip")
    print(
        json.dumps(
            {
                "state": "CAPTURED",
                "count": len(state["items"]),
                "visualStatus": "NOT_RUN",
            }
        )
    )


if __name__ == "__main__":
    main()
