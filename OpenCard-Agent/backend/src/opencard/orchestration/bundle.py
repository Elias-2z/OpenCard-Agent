"""Portable evidence copies, not portable M03 receipts or a new delivery verdict."""

import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile

from pydantic import Field

from opencard.contracts.adaptation import PreviewObservation
from opencard.contracts.base import ArtifactRef, Contract
from opencard.contracts.io import parse_json
from opencard.contracts.preview_link import TaskPreviewAttachment
from opencard.contracts.tasks import TaskService, TaskView
from opencard.validation.adaptation import summarize_adaptation

MAX_BYTES = 512 * 1024 * 1024
MAX_MEMBERS = 4096


class BundleEntry(Contract):
    ref: ArtifactRef
    member: str
    bytes: int = Field(ge=0, le=MAX_BYTES)


class WorkflowBundle(Contract):
    kind: Literal["workflow_evidence_bundle"] = "workflow_evidence_bundle"
    bundle_version: Literal[1] = 1
    verification_scope: Literal["copied_bytes_and_report_consistency"] = (
        "copied_bytes_and_report_consistency"
    )
    task: TaskView
    artifacts: list[BundleEntry] = Field(min_length=1, max_length=MAX_MEMBERS - 1)
    preview_reports: list[TaskPreviewAttachment]


def verify_bundle(path: Path) -> WorkflowBundle:
    """Read without extraction, model calls, SDK or task-store writes.

    Hashes protect internal consistency, not authenticity: the package does not
    carry M03's authoritative SQLite receipts or a digital signature.
    """
    with ZipFile(path) as archive:
        members = archive.infolist()
        names = [m.filename for m in members]
        if (
            len(members) > MAX_MEMBERS
            or len(set(names)) != len(names)
            or sum(m.file_size for m in members) > MAX_BYTES
            or "manifest.json" not in names
            or archive.getinfo("manifest.json").file_size > 2 * 1024 * 1024
        ):
            raise ValueError("Invalid or oversized bundle")
        bundle = WorkflowBundle.model_validate(parse_json(archive.read("manifest.json")))
        if bundle.task.state != "COMPLETED" or bundle.task.cancel_requested:
            raise ValueError("Only completed source/build tasks can be bundled")
        if [e.ref for e in bundle.artifacts] != bundle.task.latest_artifacts:
            raise ValueError("Bundle must retain every accepted artifact revision")
        if not {"source_archive", "hap"} <= {e.ref.kind for e in bundle.artifacts}:
            raise ValueError("Completed delivery requires source archive and HAP")
        expected = [f"artifacts/{i:04d}.data" for i in range(len(bundle.artifacts))]
        if [e.member for e in bundle.artifacts] != expected or set(names) != {
            "manifest.json",
            *expected,
        }:
            raise ValueError("Unexpected bundle member")
        identities = [(e.ref.artifact_id, e.ref.revision) for e in bundle.artifacts]
        if len(identities) != len(set(identities)):
            raise ValueError("Duplicate artifact identity")
        entries = {
            identity: entry for identity, entry in zip(identities, bundle.artifacts, strict=True)
        }

        def read(ref: ArtifactRef) -> bytes:
            entry = entries.get((ref.artifact_id, ref.revision))
            if entry is None or entry.ref != ref:
                raise ValueError("Missing report dependency")
            if archive.getinfo(entry.member).file_size != entry.bytes:
                raise ValueError("Artifact size mismatch")
            raw = archive.read(entry.member)
            if hashlib.sha256(raw).hexdigest() != ref.sha256:
                raise ValueError("Artifact hash mismatch")
            return raw

        for entry in bundle.artifacts:
            read(entry.ref)
        if len(bundle.preview_reports) != len(bundle.task.preview_reports):
            raise ValueError("Missing preview report")
        for ref, report in zip(bundle.task.preview_reports, bundle.preview_reports, strict=True):
            if (
                ref.kind != "raw_log"
                or TaskPreviewAttachment.model_validate_json(read(ref)) != report
            ):
                raise ValueError("Preview report differs from copied artifact")
            if report.request_id != bundle.task.request_id:
                raise ValueError("Preview report belongs to another task")
            for dependency in (
                report.production_source,
                report.production_card,
                report.review_criteria,
            ):
                read(dependency)
            observations = [
                PreviewObservation.model_validate_json(read(r)) for r in report.observations
            ]
            for observation in observations:
                for kind, digest in (
                    ("source_manifest", observation.case.source_sha256),
                    ("user_input", observation.case.input_sha256),
                ):
                    if not any(
                        e.ref.kind == kind and e.ref.sha256 == digest for e in bundle.artifacts
                    ):
                        raise ValueError("Missing observation source or input")
            if summarize_adaptation(report.cases, observations, read) != report.summary:
                raise ValueError("Preview summary mismatch")
        return bundle


def export_bundle(service: TaskService, request_id: str, output: Path) -> WorkflowBundle:
    """Only copy accepted bytes; atomically publish without replacing user files."""
    if output.exists() or output.is_symlink():
        raise FileExistsError("Bundle output already exists")
    view = service.get(request_id)
    if view.state != "COMPLETED" or view.cancel_requested:
        raise ValueError("Only completed source/build tasks can be bundled")
    reports = service.preview_reports(request_id)  # Revalidate local M03 receipts first.
    entries = []
    with TemporaryDirectory(prefix=".opencard-bundle-", dir=output.parent) as temp:
        staged = Path(temp) / "bundle.zip"
        with ZipFile(staged, "w", compression=ZIP_DEFLATED) as archive:
            total = 0
            for i, ref in enumerate(view.latest_artifacts):
                raw = service.read_artifact(request_id, ref.artifact_id, ref.revision)
                total += len(raw)
                if total > MAX_BYTES or i >= MAX_MEMBERS - 1:
                    raise ValueError("Bundle exceeds delivery budget")
                if hashlib.sha256(raw).hexdigest() != ref.sha256:
                    raise ValueError("Exported artifact hash differs from snapshot")
                member = f"artifacts/{i:04d}.data"
                entries.append(BundleEntry(ref=ref, member=member, bytes=len(raw)))
                archive.writestr(member, raw)
            bundle = WorkflowBundle(task=view, artifacts=entries, preview_reports=reports)
            archive.writestr("manifest.json", bundle.model_dump_json(by_alias=True, indent=2))
        # Reject concurrent attachment/cancellation rather than exporting mixed snapshots.
        if service.get(request_id) != view:
            raise ValueError("Task changed during bundle export; retry explicitly")
        verify_bundle(staged)
        # Same-filesystem hard link is atomic and fails even for an existing symlink.
        os.link(staged, output)
    return bundle
