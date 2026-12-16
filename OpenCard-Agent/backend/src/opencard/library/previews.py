"""Only attested task-local captures or explicitly labelled App data rendering."""

import hashlib
from typing import Any

from opencard.contracts import CardSpec
from opencard.contracts.adaptation import PreviewObservation
from opencard.contracts.base import ArtifactRef
from opencard.contracts.internal import PortError
from opencard.mobile_preview import reading_preview
from opencard.orchestration.manual_preview import validate_png
from opencard.orchestration.preview_link import attachment_refs, read_attachment
from opencard.trend_preview import trend_preview

from .evidence import read_ref
from .presentation import presentation
from .service import LibraryService
from .types import METADATA_LIMIT, PNG_LIMIT, LibraryError, Work

READ_LIMITS = {
    "raw_log": METADATA_LIMIT,
    "source_manifest": METADATA_LIMIT,
    "card_spec": METADATA_LIMIT,
    "user_input": METADATA_LIMIT,
    "screenshot": PNG_LIMIT,
}


def captures(
    library: LibraryService, work: Work, size: str
) -> tuple[list[dict[str, Any]], bool, bool]:
    pub, ctx = library.tasks.publications, library.context(work)
    result: list[dict[str, Any]] = []
    damaged = False
    oversized = False
    try:
        attachments = attachment_refs(pub, ctx, read_limits=READ_LIMITS)
    except (ValueError, OSError, PortError) as exc:
        return [], True, isinstance(exc, PortError) and exc.code == "ARTIFACT_TOO_LARGE"
    for ref in attachments:
        try:
            attachment = read_attachment(pub, ctx, ref, read_limits=READ_LIMITS)
            if (
                attachment.production_source != work.refs["source_manifest"]
                or attachment.production_card != work.refs["card_spec"]
            ):
                continue
            for observed in attachment.observations:
                observation = PreviewObservation.model_validate_json(
                    read_ref(pub, ctx, observed, METADATA_LIMIT)
                )
                target = observation.case.target
                screenshot = observation.screenshot
                if (
                    target.size != size
                    or target.provenance != "sdk_previewer"
                    or observation.execution_kind == "test"
                    or screenshot is None
                ):
                    continue
                key = hashlib.sha256(
                    (ref.sha256 + observed.sha256 + screenshot.sha256).encode()
                ).hexdigest()
                result.append(
                    {
                        "previewId": "pv_" + key,
                        "size": size,
                        "kind": "SDK_CAPTURE",
                        "widthVp": target.width_vp,
                        "heightVp": target.height_vp,
                        "renderStatus": observation.render_status,
                        "visualStatus": observation.visual_status,
                        "ref": screenshot,
                    }
                )
        except (ValueError, OSError, KeyError, PortError, LibraryError) as exc:
            oversized = oversized or (
                isinstance(exc, PortError) and exc.code == "ARTIFACT_TOO_LARGE"
            )
            damaged = True
    return result, damaged, oversized


def preview(library: LibraryService, work: Work, size: str) -> dict[str, object]:
    if size not in work.sizes:
        raise LibraryError("INVALID_INPUT", 422)
    items, damaged, _ = captures(library, work, size)
    if items:
        return {
            "kind": "SDK_CAPTURE",
            "size": size,
            "items": [{k: v for k, v in item.items() if k != "ref"} for item in items],
            "resourceStatus": "PARTIAL" if damaged else "AVAILABLE",
        }
    try:
        raw = read_ref(
            library.tasks.publications,
            library.context(work),
            work.refs["card_spec"],
            METADATA_LIMIT,
        )
        card = CardSpec.model_validate_json(raw)
        try:
            face = presentation(library, work, card, size)
        except (ValueError, OSError, KeyError, PortError, LibraryError):
            # Optional newer metadata cannot suppress a valid legacy data preview.
            face = None
            damaged = True
        if face is not None:
            return {
                "kind": "APP_RENDER",
                "size": size,
                "face": face,
                "resourceStatus": "PARTIAL" if damaged else "AVAILABLE",
            }
        value = reading_preview(card)
        if value is not None:
            return {
                "kind": "APP_RENDER",
                "size": size,
                "card": value,
                "resourceStatus": "PARTIAL" if damaged else "AVAILABLE",
            }
        trend = trend_preview(card)
        if trend is not None:
            return {
                "kind": "APP_RENDER",
                "size": size,
                "trend": trend,
                "resourceStatus": "PARTIAL" if damaged else "AVAILABLE",
            }
    except (ValueError, OSError, KeyError, PortError, LibraryError):
        damaged = True
    return {
        "kind": "NONE",
        "size": size,
        "resourceStatus": "UNAVAILABLE" if damaged else "AVAILABLE",
    }


def image(library: LibraryService, work: Work, preview_id: str) -> bytes:
    oversized = False
    for size in work.sizes:
        items, _, over_limit = captures(library, work, size)
        oversized = oversized or over_limit
        for item in items:
            if item["previewId"] != preview_id:
                continue
            ref: ArtifactRef = item["ref"]
            try:
                raw = read_ref(library.tasks.publications, library.context(work), ref, PNG_LIMIT)
                validate_png(raw)
                return raw
            except PortError as exc:
                raise LibraryError(
                    "RESOURCE_TOO_LARGE"
                    if exc.code == "ARTIFACT_TOO_LARGE"
                    else "WORK_RESOURCE_UNAVAILABLE",
                    413 if exc.code == "ARTIFACT_TOO_LARGE" else 409,
                ) from None
            except (ValueError, OSError):
                raise LibraryError("WORK_RESOURCE_UNAVAILABLE") from None
    if oversized:
        raise LibraryError("RESOURCE_TOO_LARGE", 413)
    raise LibraryError("PREVIEW_NOT_FOUND", 404)
