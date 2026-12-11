import pytest
from pydantic import ValidationError

from opencard.contracts.display import DisplayTargets, TargetDisplayProfile
from opencard.contracts.tasks import SubmitCommand
from opencard.validation.display_targets import require_current_display_targets


def profile(**changes: object) -> TargetDisplayProfile:
    values: dict[str, object] = dict(
        profile_id="oh20-2x2-min",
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
    values.update(changes)
    return TargetDisplayProfile.model_validate(values)


def targets(**changes: object) -> DisplayTargets:
    values: dict[str, object] = dict(
        sizes=("2x2",),
        profiles=(profile(),),
        data_case_ids=("normal", "long", "empty"),
    )
    values.update(changes)
    return DisplayTargets.model_validate(values)


def test_roundtrip_and_admission() -> None:
    value = targets()
    assert DisplayTargets.model_validate_json(value.model_dump_json(by_alias=True)) == value
    assert require_current_display_targets(value) is value
    with pytest.raises(ValidationError):
        value.max_cases = 1


@pytest.mark.parametrize(
    "changes",
    [
        {"unit": "px"},
        {"width_vp": 0},
        {"height_vp": -1},
        {"width_vp": float("nan")},
        {"width_vp": float("inf")},
        {"width_vp": "132"},
        {"width_vp": True},
        {"size": "3x3"},
        {"evidence": " "},
        {"revision": True},
        {"unknown": 1},
    ],
)
def test_invalid_profile(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        profile(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"sizes": ("2x2", "2x2")},
        {"sizes": ("2x2", "2x4")},
        {"profiles": (profile(), profile())},
        {"data_case_ids": ("normal", "normal")},
        {"data_case_ids": (" ",)},
        {"max_cases": 2},
        {"profiles": ()},
    ],
)
def test_invalid_matrix(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        targets(**changes)


def test_candidate_size_not_executable() -> None:
    candidate = targets(sizes=("2x4",), profiles=(profile(size="2x4"),))
    with pytest.raises(ValueError, match="only 2x2"):
        require_current_display_targets(candidate)


@pytest.mark.parametrize(
    "changes",
    [
        {"runtime_os": "HarmonyOS"},
        {"api_version": 23},
        {"provenance": "synthetic"},
        {"host": "Unknown"},
    ],
)
def test_wrong_platform_or_synthetic_not_admitted(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        require_current_display_targets(targets(profiles=(profile(**changes),)))


def test_case_budget_boundary() -> None:
    assert len(targets(data_case_ids=tuple(f"data-{i}" for i in range(32))).data_case_ids) == 32
    with pytest.raises(ValidationError):
        targets(data_case_ids=tuple(f"data-{i}" for i in range(33)))


def test_submission_compatibility() -> None:
    assert SubmitCommand(description="任务", idempotency_key="old").sizes == ["2x2"]
    with pytest.raises(ValidationError):
        SubmitCommand.model_validate(dict(description="任务", idempotencyKey="new", sizes=["2x4"]))
