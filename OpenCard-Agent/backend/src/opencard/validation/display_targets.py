"""Admission for the currently implemented OpenHarmony static generator."""
from opencard.contracts.display import DisplayTargets


def require_current_display_targets(targets: DisplayTargets) -> DisplayTargets:
    """Check target admission only; this does not prove rendering or adaptation."""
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
