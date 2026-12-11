"""Validate delivery facts without relying on disposable build workspaces."""

import hashlib
import io
import zipfile

from opencard.contracts import CardSpec, LayoutSpec, parse_contract
from opencard.contracts.artifacts import SourceManifest
from opencard.contracts.base import ArtifactRef, Contract
from opencard.contracts.internal import BuildObservation, RuntimeContext
from opencard.contracts.io import parse_json
from opencard.model_flow import FlowResult
from opencard.orchestration.publication import RequestArtifacts

from .types import METADATA_LIMIT, LibraryError


def read_ref(pub: RequestArtifacts, ctx: RuntimeContext, ref: ArtifactRef, limit: int) -> bytes:
    if ref not in pub.list_refs(ctx):
        raise LibraryError("WORK_RESOURCE_UNAVAILABLE")
    return pub.files.read_verified(ctx, ref, max_bytes=limit)


class ExecutionEvidence(Contract):
    schema_version: str
    kind: str
    flow: FlowResult
    build_observation: BuildObservation
    build_log: str


def archive_matches(raw: bytes, manifest: SourceManifest) -> bool:
    expected = {f.path: f for f in manifest.files}
    if (
        len(expected) != len(manifest.files)
        or any(f.bytes < 0 for f in manifest.files)
        or sum(f.bytes for f in manifest.files) > 64 * 1024 * 1024
    ):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names = archive.namelist()
            if len(set(names)) != len(names) or set(names) != set(expected):
                return False
            for name in names:
                item = expected[name]
                if archive.getinfo(name).file_size != item.bytes:
                    return False
                digest = hashlib.sha256()
                remaining = item.bytes
                with archive.open(name) as stream:
                    while remaining:
                        chunk = stream.read(min(65536, remaining))
                        if not chunk:
                            return False
                        digest.update(chunk)
                        remaining -= len(chunk)
                    if stream.read(1):
                        return False
                if digest.hexdigest() != item.sha256:
                    return False
    except (ValueError, OSError, zipfile.BadZipFile, RuntimeError):
        return False
    return True


def validate_delivery(
    pub: RequestArtifacts, ctx: RuntimeContext
) -> tuple[CardSpec, dict[str, ArtifactRef]]:
    accepted = pub.list_refs(ctx)
    proofs: list[tuple[ExecutionEvidence, ArtifactRef]] = []
    for ref in sorted(accepted, key=lambda r: r.revision, reverse=True):
        if ref.kind != "raw_log":
            continue
        raw = read_ref(pub, ctx, ref, METADATA_LIMIT)
        try:
            value = parse_json(raw)
            if isinstance(value, dict) and value.get("kind") == "execution_evidence":
                proofs.append((ExecutionEvidence.model_validate_json(raw), ref))
        except ValueError:
            continue
    for evidence, proof_ref in proofs:
        report = evidence.build_observation
        if not (
            evidence.flow.status == "PASS"
            and evidence.flow.build_status == "PASS"
            and report.status == "PASS"
            and report.execution_kind == "tool"
            and report.compiler_executed
            and report.exit_code == 0
        ):
            continue
        manifest_ref = next(
            (
                r
                for r in accepted
                if r.kind == "source_manifest" and r.sha256 == report.source_manifest_sha256
            ),
            None,
        )
        hap_ref = next(
            (r for r in accepted if r.kind == "hap" and r.sha256 == report.hap_sha256), None
        )
        if manifest_ref is None or hap_ref is None:
            continue
        manifest = parse_contract(
            "source-manifest", read_ref(pub, ctx, manifest_ref, METADATA_LIMIT)
        )
        assert isinstance(manifest, SourceManifest)
        # These are the accepted bytes, not paths recorded in old build observations.
        read_ref(pub, ctx, hap_ref, 64 * 1024 * 1024)
        for layout_ref in sorted(accepted, key=lambda r: r.revision, reverse=True):
            if layout_ref.kind != "layout_spec":
                continue
            layout = parse_contract("layout-spec", read_ref(pub, ctx, layout_ref, METADATA_LIMIT))
            assert isinstance(layout, LayoutSpec)
            if layout.card_spec_ref not in accepted:
                continue
            card_ref = layout.card_spec_ref
            card = parse_contract("card-spec", read_ref(pub, ctx, card_ref, METADATA_LIMIT))
            assert isinstance(card, CardSpec)
            if card.card_id != manifest.card_id or layout.card_id != card.card_id:
                continue
            if set(card.sizes) != {v.size for v in layout.variants}:
                continue
            for source_ref in sorted(accepted, key=lambda r: r.revision, reverse=True):
                if source_ref.kind != "source_archive":
                    continue
                if archive_matches(read_ref(pub, ctx, source_ref, 64 * 1024 * 1024), manifest):
                    return card, {
                        "card_spec": card_ref,
                        "layout_spec": layout_ref,
                        "source_manifest": manifest_ref,
                        "source_archive": source_ref,
                        "hap": hap_ref,
                        "execution_evidence": proof_ref,
                    }
    raise LibraryError("BUILD_EVIDENCE_INVALID")
