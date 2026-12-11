"""Explicit source/build admission for OpenHarmony static card tasks."""

from opencard.contracts.artifacts import CapabilityProfile
from opencard.contracts.base import Size
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import PortError


def require_current_display_targets(targets: DisplayTargets) -> DisplayTargets:
    """Legacy 2x2 guard; new model/task callers use require_model_scope."""
    if targets.sizes != ("2x2",):
        raise ValueError("Current generator supports only 2x2")
    return require_static_design_targets(targets)


def require_static_design_targets(targets: DisplayTargets) -> DisplayTargets:
    """Platform constraints for role planning; does not open task admission."""
    for profile in targets.profiles:
        if profile.runtime_os != "OpenHarmony" or profile.api_version != 20:
            raise ValueError("Current target is OpenHarmony API20")
        if profile.host != "Previewer" or profile.provenance != "sdk_previewer":
            raise ValueError("Current admission requires an SDK Previewer target")
    return targets


def require_model_scope(
    sizes: tuple[Size, ...], targets: DisplayTargets | None, profile: CapabilityProfile
) -> None:
    """Shared flow admission; verified means supported source/build, not visual PASS."""
    if not 1 <= len(sizes) <= 3 or len(set(sizes)) != len(sizes):
        raise PortError("UNSUPPORTED_CAPABILITY", "Invalid requested sizes")
    if sizes != ("2x2",) and targets is None:
        raise PortError("UNSUPPORTED_DISPLAY_TARGET", "Explicit targets required")
    if targets is not None:
        try:
            require_static_design_targets(targets)
            if set(sizes) != set(targets.sizes):
                raise ValueError("Target sizes differ")
        except ValueError as exc:
            raise PortError("UNSUPPORTED_DISPLAY_TARGET", "Invalid task targets") from exc
    if (
        profile.runtime_os != "OpenHarmony"
        or profile.api_version != 20
        or any(
            not any(c.id == name and c.status == "verified" for c in profile.components)
            for name in ("text", "column")
        )
        or any(
            not any(c.size == size and c.status == "verified" for c in profile.sizes)
            for size in sizes
        )
    ):
        raise PortError("UNSUPPORTED_CAPABILITY", "Verified requested sizes/Column/Text required")
