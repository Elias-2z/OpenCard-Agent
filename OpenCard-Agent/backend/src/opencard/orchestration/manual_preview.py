"""Explicit manual capture registration; does not drive or certify a renderer."""

import hashlib
import struct
import zlib
from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from opencard.contracts import serialize_contract
from opencard.contracts.adaptation import AdaptationCase, PreviewObservation
from opencard.contracts.base import ArtifactRef, Contract
from opencard.contracts.internal import RuntimeContext, WorkspaceSnapshot
from opencard.generation import verify_snapshot
from opencard.orchestration.publication import RequestArtifacts


class ManualReview(Contract):
    renderer: str = Field(min_length=1, max_length=256)
    reviewer: str = Field(min_length=1, max_length=128)
    captured_at: str
    visual_status: Literal["PASS", "FAIL", "NOT_RUN"] = "NOT_RUN"
    note: str = Field(min_length=1, max_length=4096)

    @field_validator("renderer", "reviewer", "note")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Review metadata cannot be blank")
        return value

    @field_validator("captured_at")
    @classmethod
    def timezone_required(cls, value: str) -> str:
        if datetime.fromisoformat(value).tzinfo is None:
            raise ValueError("Capture time requires timezone")
        return value


def validate_png(content: bytes) -> None:
    """Check bounded PNG structure/CRC, not visual correctness."""
    if len(content) > 8 * 1024 * 1024 or not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("PNG capture must be at most 8 MiB")
    offset, header, image = 8, False, False
    while offset + 12 <= len(content):
        length = int.from_bytes(content[offset : offset + 4], "big")
        kind = content[offset + 4 : offset + 8]
        end = offset + 12 + length
        if end > len(content):
            raise ValueError("Truncated PNG chunk")
        payload = content[offset + 8 : offset + 8 + length]
        crc = int.from_bytes(content[end - 4 : end], "big")
        if zlib.crc32(kind + payload) != crc:
            raise ValueError("PNG checksum mismatch")
        if not header:
            if kind != b"IHDR" or length != 13:
                raise ValueError("PNG requires IHDR")
            width, height = struct.unpack(">II", payload[:8])
            if not width or not height or width * height > 16_777_216:
                raise ValueError("Unsupported capture dimensions")
            header = True
        elif kind == b"IHDR":
            raise ValueError("Duplicate PNG header")
        if kind == b"IDAT":
            image = image or bool(length)
        if kind == b"IEND":
            if length or not image or end != len(content):
                raise ValueError("Invalid PNG end")
            return
        offset = end
    raise ValueError("PNG capture is incomplete")


def register_manual_preview(
    publications: RequestArtifacts,
    context: RuntimeContext,
    case: AdaptationCase,
    snapshot: WorkspaceSnapshot,
    input_bytes: bytes,
    screenshot: bytes,
    review: ManualReview,
) -> tuple[ArtifactRef, ArtifactRef]:
    # Validate all local inputs before accepting any evidence.
    verify_snapshot(snapshot)
    if hashlib.sha256(serialize_contract(snapshot.manifest)).hexdigest() != case.source_sha256:
        raise ValueError("Capture source differs from planned snapshot")
    if hashlib.sha256(input_bytes).hexdigest() != case.input_sha256:
        raise ValueError("Capture input differs from planned data case")
    if len(input_bytes) > 2 * 1024 * 1024:
        raise ValueError("Capture input exceeds budget")
    if case.target.provenance == "synthetic":
        raise ValueError("Synthetic targets are not real preview evidence")
    validate_png(screenshot)
    publications.publish(context, "source_manifest", serialize_contract(snapshot.manifest))
    publications.publish(context, "user_input", input_bytes)
    image = publications.publish(context, "screenshot", screenshot)
    observation = PreviewObservation(
        case=case,
        execution_kind="manual",
        renderer=review.renderer,
        reviewer=review.reviewer,
        recorded_at=review.captured_at,
        render_status="PASS",
        visual_status=review.visual_status,
        note=review.note,
        screenshot=image,
    )
    record = publications.publish(context, "raw_log", serialize_contract(observation))
    return image, record
