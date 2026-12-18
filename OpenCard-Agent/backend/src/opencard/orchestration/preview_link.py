"""Import attested evidence only when its input, target and preview source match."""

import hashlib
from collections.abc import Mapping
from pathlib import Path
from tempfile import TemporaryDirectory

from opencard.contracts import serialize_contract
from opencard.contracts.adaptation import AdaptationCase, PreviewObservation
from opencard.contracts.base import ArtifactRef
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import RuntimeContext, WorkspaceSnapshot
from opencard.contracts.io import parse_json
from opencard.contracts.preview_link import PreviewSelection, TaskPreviewAttachment
from opencard.generation import verify_snapshot
from opencard.generation.preview import seed_preview_snapshot

from .adaptation_report import report_registered_cases
from .manual_preview import validate_png
from .publication import RequestArtifacts


def attachment_refs(
    pub: RequestArtifacts, ctx: RuntimeContext, *, read_limits: Mapping[str, int] | None = None
) -> list[ArtifactRef]:
    refs = []
    for ref in pub.list_refs(ctx):
        if ref.kind != "raw_log":
            continue
        raw = (
            pub.files.read_verified(ctx, ref)
            if read_limits is None
            else pub.files.read_verified(ctx, ref, max_bytes=read_limits.get(ref.kind))
        )
        try:
            value = parse_json(raw)
        except ValueError:
            continue  # Criteria can be Markdown, other raw logs have other shapes.
        if isinstance(value, dict) and value.get("kind") == "task_preview_attachment":
            TaskPreviewAttachment.model_validate(value)
            refs.append(ref)
    return refs


def read_attachment(
    pub: RequestArtifacts,
    ctx: RuntimeContext,
    ref: ArtifactRef,
    *,
    read_limits: Mapping[str, int] | None = None,
) -> TaskPreviewAttachment:
    def read(item: ArtifactRef) -> bytes:
        if read_limits is None:
            return pub.files.read_verified(ctx, item)
        return pub.files.read_verified(ctx, item, max_bytes=read_limits.get(item.kind))

    accepted = pub.list_refs(ctx)
    if ref not in accepted or ref.kind != "raw_log":
        raise ValueError("Attachment must be locally accepted")
    value = TaskPreviewAttachment.model_validate_json(read(ref))
    if value.request_id != ctx.request_id:
        raise ValueError("Attachment belongs to another task")
    for item in (value.production_source, value.production_card, value.review_criteria):
        if item not in accepted:
            raise ValueError("Attachment dependency is not locally accepted")
        read(item)
    summary = report_registered_cases(
        pub, ctx, value.cases, value.observations, read_limits=read_limits
    )
    if summary != value.summary:
        raise ValueError("Stored preview summary differs from accepted observations")
    return value


def attach_preview(
    pub: RequestArtifacts,
    ctx: RuntimeContext,
    source: RequestArtifacts,
    source_ctx: RuntimeContext,
    selection: PreviewSelection,
    snapshot: WorkspaceSnapshot,
    card_bytes: bytes,
    source_ref: ArtifactRef,
    card_ref: ArtifactRef,
    targets: DisplayTargets,
) -> ArtifactRef:
    if (selection.evidence_task_id, selection.evidence_request_id) != (
        source_ctx.task_id,
        source_ctx.request_id,
    ):
        raise ValueError("Source context differs from selection")
    if len(targets.data_case_ids) != 1:
        raise ValueError("Only one production data case can be linked in this slice")
    verify_snapshot(snapshot)
    if source_ref.sha256 != hashlib.sha256(serialize_contract(snapshot.manifest)).hexdigest():
        raise ValueError("Production source identity differs")
    if card_ref.sha256 != hashlib.sha256(card_bytes).hexdigest():
        raise ValueError("Production input identity differs")
    accepted = source.list_refs(source_ctx)
    if selection.criteria_ref.kind != "raw_log" or selection.criteria_ref not in accepted:
        raise ValueError("Review criteria require accepted evidence")
    criteria_bytes = source.files.read_verified(source_ctx, selection.criteria_ref)
    profiles = {p.profile_id: p for p in targets.profiles}
    observations = []
    for ref in selection.observations:
        if ref.kind != "raw_log" or ref not in accepted:
            raise ValueError("Observation requires accepted evidence")
        observations.append(
            PreviewObservation.model_validate_json(source.files.read_verified(source_ctx, ref))
        )
    # All checks, including PNG reads, run before publishing anything to the task.
    snapshots = {}
    with TemporaryDirectory(prefix="opencard-preview-link-") as temp:
        for size in targets.sizes:
            snapshots[size] = (
                seed_preview_snapshot(snapshot, size, Path(temp) / size)
                if len(targets.sizes) > 1
                else snapshot
            )
        expected = {
            size: hashlib.sha256(serialize_contract(s.manifest)).hexdigest()
            for size, s in snapshots.items()
        }
        component_snapshots = {
            size: seed_preview_snapshot(
                snapshot,
                size,
                Path(temp) / ("component-" + size),
                component_preview=True,
                seed_size=len(targets.sizes) > 1,
            )
            for size in targets.sizes
            if any(
                item.case.target.size == size and item.case.source_sha256 != expected[size]
                for item in observations
            )
        }
        component_hashes = {
            size: hashlib.sha256(serialize_contract(s.manifest)).hexdigest()
            for size, s in component_snapshots.items()
        }
        matched = {}
        for item in observations:
            case = item.case
            if (
                case.data_case_id != targets.data_case_ids[0]
                or case.input_sha256 != card_ref.sha256
                or profiles.get(case.target.profile_id) != case.target
                or case.source_sha256
                not in (expected.get(case.target.size), component_hashes.get(case.target.size))
            ):
                raise ValueError("Preview source, input or target does not belong to this task")
            if case.target.profile_id in matched:
                raise ValueError("Duplicate target observation")
            matched[case.target.profile_id] = case
        cases = [
            matched.get(p.profile_id)
            or AdaptationCase(
                case_id="case_"
                + hashlib.sha256((p.profile_id + expected[p.size]).encode()).hexdigest()[:24],
                target=p,
                data_case_id=targets.data_case_ids[0],
                source_sha256=expected[p.size],
                input_sha256=card_ref.sha256,
            )
            for p in targets.profiles
        ]
        report_registered_cases(source, source_ctx, cases, selection.observations)
        images = {}
        for item in observations:
            if item.screenshot is not None:
                content = source.files.read_verified(source_ctx, item.screenshot)
                validate_png(content)
                images[item.screenshot.sha256] = content
        # Evidence copies are request-local. No source archive or HAP is republished.
        criteria = pub.publish(ctx, "raw_log", criteria_bytes)
        pub.publish(ctx, "user_input", card_bytes)
        for s in snapshots.values():
            pub.publish(ctx, "source_manifest", serialize_contract(s.manifest))
        for s in component_snapshots.values():
            pub.publish(ctx, "source_manifest", serialize_contract(s.manifest))
        local_refs = []
        for item in observations:
            local_image = (
                pub.publish(ctx, "screenshot", images[item.screenshot.sha256])
                if item.screenshot is not None
                else None
            )
            local = item.model_copy(update={"screenshot": local_image})
            local_refs.append(pub.publish(ctx, "raw_log", serialize_contract(local)))
        summary = report_registered_cases(pub, ctx, cases, local_refs)
        result = TaskPreviewAttachment(
            kind="task_preview_attachment",
            link_version=1,
            request_id=ctx.request_id,
            production_source=source_ref,
            production_card=card_ref,
            review_criteria=criteria,
            source_evidence=selection,
            cases=cases,
            observations=local_refs,
            summary=summary,
        )
        return pub.publish(ctx, "raw_log", serialize_contract(result))
