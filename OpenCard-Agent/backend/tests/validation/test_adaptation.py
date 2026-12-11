import hashlib

import pytest
from pydantic import ValidationError

from opencard.contracts.adaptation import PreviewObservation
from opencard.contracts.base import ArtifactRef
from opencard.contracts.display import DisplayTargets, TargetDisplayProfile
from opencard.validation.adaptation import plan_cases, summarize_adaptation

# Test bytes are deliberately not rendering evidence.
PNG = b"\x89PNG\r\n\x1a\nfixture-only"


def cases():
    target = TargetDisplayProfile(
        profile_id="minimum",
        revision=1,
        runtime_os="OpenHarmony",
        api_version=20,
        host="Previewer",
        size="2x2",
        width_vp=132.0,
        height_vp=132.0,
        provenance="sdk_previewer",
        evidence="docs/preview-report.md",
    )
    targets = DisplayTargets(sizes=("2x2",), profiles=(target,), data_case_ids=("normal", "long"))
    return plan_cases(
        targets, {"normal": "a" * 64, "long": "b" * 64}, {"normal": "c" * 64, "long": "d" * 64}
    )


def observation(case, **changes):
    values = dict(
        case=case,
        execution_kind="manual",
        renderer="fixture-renderer",
        reviewer="test-reviewer",
        recorded_at="2026-11-16T12:00:00+08:00",
        render_status="PASS",
        visual_status="PASS",
        note="Test-only attestation for aggregation behavior",
        screenshot=ArtifactRef(
            artifact_id="image",
            kind="screenshot",
            revision=1,
            path="image.png",
            sha256=hashlib.sha256(PNG).hexdigest(),
            schema_version="0.1.0",
        ),
    )
    values.update(changes)
    return PreviewObservation(**values)


def test_missing_cases_keep_denominator():
    matrix = cases()
    result = summarize_adaptation(matrix, [observation(matrix[0])], lambda ref: PNG)
    assert result.status == "NOT_RUN" and result.planned == 2
    assert result.passed == 1 and result.not_run == 1
    assert result.planned_pass_rate == 0.5 and result.execution_coverage == 0.5


def test_fake_never_produces_pass():
    matrix = cases()
    result = summarize_adaptation(
        matrix,
        [observation(matrix[0], execution_kind="test")],
        lambda ref: pytest.fail("Do not read fake evidence"),
    )
    assert result.passed == 0 and result.blocked == 1


def test_stale_input_or_viewport_rejected():
    matrix = cases()
    for stale in [
        matrix[0].model_copy(update={"source_sha256": "f" * 64}),
        matrix[0].model_copy(update={"input_sha256": "f" * 64}),
        matrix[0].model_copy(
            update={"target": matrix[0].target.model_copy(update={"width_vp": 140.0})}
        ),
    ]:
        with pytest.raises(ValueError, match="stale"):
            summarize_adaptation(matrix, [observation(stale)], lambda ref: PNG)


def test_duplicate_case_and_reused_screenshot_rejected():
    matrix = cases()
    with pytest.raises(ValueError, match="Duplicate"):
        summarize_adaptation([matrix[0], matrix[0]], [], lambda ref: PNG)
    with pytest.raises(ValueError, match="reused"):
        summarize_adaptation(matrix, [observation(c) for c in matrix], lambda ref: PNG)


@pytest.mark.parametrize("content", [b"changed", b"not-png"])
def test_invalid_capture_rejected(content):
    matrix = cases()
    item = observation(matrix[0])
    if content == b"not-png":
        item = item.model_copy(
            update={
                "screenshot": item.screenshot.model_copy(
                    update={"sha256": hashlib.sha256(content).hexdigest()}
                )
            }
        )
    with pytest.raises(ValueError):
        summarize_adaptation(matrix, [item], lambda ref: content)


def test_failed_visual_outweighs_missing_case():
    matrix = cases()
    result = summarize_adaptation(
        matrix, [observation(matrix[0], visual_status="FAIL")], lambda ref: PNG
    )
    assert result.status == "FAIL" and result.failed == 1 and result.not_run == 1


def test_empty_matrix_is_not_success():
    result = summarize_adaptation([], [], lambda ref: PNG)
    assert result.status == "NOT_RUN" and result.planned_pass_rate is None


@pytest.mark.parametrize(
    "changes", [{"screenshot": None}, {"reviewer": " "}, {"recorded_at": "2026-11-16T12:00:00"}]
)
def test_pass_needs_attestation_and_capture(changes):
    with pytest.raises(ValidationError):
        observation(cases()[0], **changes)
