"""Build a matrix report only from request-local accepted observation receipts."""

from collections.abc import Mapping, Sequence

from opencard.contracts.adaptation import AdaptationCase, AdaptationSummary, PreviewObservation
from opencard.contracts.base import ArtifactRef
from opencard.contracts.internal import RuntimeContext
from opencard.validation.adaptation import summarize_adaptation

from .publication import RequestArtifacts


def report_registered_cases(
    publications: RequestArtifacts,
    context: RuntimeContext,
    cases: Sequence[AdaptationCase],
    records: Sequence[ArtifactRef],
    *,
    read_limits: Mapping[str, int] | None = None,
) -> AdaptationSummary:
    def read(ref: ArtifactRef) -> bytes:
        if read_limits is None:
            return publications.files.read_verified(context, ref)
        return publications.files.read_verified(context, ref, max_bytes=read_limits.get(ref.kind))

    accepted = publications.list_refs(context)
    if len(records) > 32:
        raise ValueError("Observation budget exceeded")
    observations: list[PreviewObservation] = []
    for ref in records:
        if ref.kind != "raw_log" or ref not in accepted:
            raise ValueError("Observation requires request-local atomic acceptance receipt")
        item = PreviewObservation.model_validate_json(read(ref))
        for kind, digest in (
            ("source_manifest", item.case.source_sha256),
            ("user_input", item.case.input_sha256),
        ):
            matches = [
                candidate
                for candidate in accepted
                if candidate.kind == kind and candidate.sha256 == digest
            ]
            if not matches:
                raise ValueError("Case source/input requires atomic acceptance receipt")
            read(matches[0])
        if item.screenshot is not None and item.screenshot not in accepted:
            raise ValueError("Screenshot requires request-local atomic acceptance receipt")
        observations.append(item)
    return summarize_adaptation(cases, observations, read)
