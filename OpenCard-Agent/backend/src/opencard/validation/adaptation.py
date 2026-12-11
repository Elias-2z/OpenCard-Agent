"""Bounded matrix accounting; missing and fake observations never become PASS."""

import hashlib
from collections.abc import Callable, Mapping, Sequence

from opencard.contracts.adaptation import AdaptationCase, AdaptationSummary, PreviewObservation
from opencard.contracts.base import ArtifactRef, Status
from opencard.contracts.display import DisplayTargets


def plan_cases(
    targets: DisplayTargets, sources: Mapping[str, str], inputs: Mapping[str, str]
) -> tuple[AdaptationCase, ...]:
    if set(sources) != set(targets.data_case_ids) or set(inputs) != set(targets.data_case_ids):
        raise ValueError("Each data case needs its own source and input identity")
    return tuple(
        AdaptationCase(
            case_id="case_"
            + hashlib.sha256(
                f"{profile.profile_id}\0{profile.revision}\0{data_id}".encode()
            ).hexdigest()[:24],
            target=profile,
            data_case_id=data_id,
            source_sha256=sources[data_id],
            input_sha256=inputs[data_id],
        )
        for profile in targets.profiles
        for data_id in targets.data_case_ids
    )


def summarize_adaptation(
    cases: Sequence[AdaptationCase],
    observations: Sequence[PreviewObservation],
    read_verified: Callable[[ArtifactRef], bytes],
) -> AdaptationSummary:
    if len(cases) > 32 or len(observations) > 32:
        raise ValueError("Case budget exceeded")
    planned = {case.case_id: case for case in cases}
    if len(planned) != len(cases):
        raise ValueError("Duplicate planned case")
    seen: set[str] = set()
    statuses: list[Status] = []
    screenshots: set[str] = set()
    rendered = 0
    for observation in observations:
        case = observation.case
        if case.case_id in seen or planned.get(case.case_id) != case:
            raise ValueError("Unknown, duplicate or stale observation")
        seen.add(case.case_id)
        if observation.execution_kind == "test" or case.target.provenance == "synthetic":
            statuses.append("BLOCKED")
            continue
        if observation.screenshot is not None:
            ref = observation.screenshot
            content = read_verified(ref)
            if hashlib.sha256(content).hexdigest() != ref.sha256:
                raise ValueError("Screenshot hash mismatch")
            if not content.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("PNG capture required")
            if ref.sha256 in screenshots:
                raise ValueError("Screenshot reused across cases")
            screenshots.add(ref.sha256)
        if observation.render_status == "PASS":
            rendered += 1
        pair = (observation.render_status, observation.visual_status)
        statuses.append(next((s for s in ("FAIL", "BLOCKED", "NOT_RUN") if s in pair), "PASS"))
    statuses.extend(["NOT_RUN"] * (len(cases) - len(seen)))
    overall: Status = next(
        (s for s in ("FAIL", "BLOCKED", "NOT_RUN") if s in statuses),
        "PASS" if cases else "NOT_RUN",
    )
    p = statuses.count("PASS")
    f = statuses.count("FAIL")
    b = statuses.count("BLOCKED")
    u = statuses.count("NOT_RUN")
    n = len(cases)
    return AdaptationSummary(
        status=overall,
        planned=n,
        rendered=rendered,
        passed=p,
        failed=f,
        blocked=b,
        not_run=u,
        planned_pass_rate=p / n if n else None,
        execution_coverage=(p + f) / n if n else None,
    )
