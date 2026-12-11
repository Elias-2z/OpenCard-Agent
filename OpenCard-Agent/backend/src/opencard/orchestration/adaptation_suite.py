"""Prepare bounded, source-bound preview cases without invoking external tools."""

import hashlib
import json
import re
from collections.abc import Mapping
from pathlib import Path

from opencard.contracts import serialize_contract
from opencard.contracts.adaptation import AdaptationCase
from opencard.contracts.display import DisplayTargets
from opencard.generation import generate_project
from opencard.generation.preview import seed_preview_snapshot
from opencard.validation.adaptation import summarize_adaptation


def prepare_suite(
    inputs: Mapping[str, tuple[Path, Path]],
    targets: DisplayTargets,
    template: Path,
    template_manifest: Path,
    output: Path,
) -> tuple[AdaptationCase, ...]:
    if set(inputs) != set(targets.data_case_ids):
        raise ValueError("Inputs must cover exactly the planned data cases")
    if any(not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", key) for key in inputs):
        raise ValueError("Unsafe data case identity")
    if output.exists() or output.is_symlink():
        raise ValueError("Suite output must be new")
    root = output.resolve()
    protected = [
        template.resolve(),
        template_manifest.resolve(),
        *(p.resolve() for pair in inputs.values() for p in pair),
    ]
    if any(
        root == path or root.is_relative_to(path) or path.is_relative_to(root) for path in protected
    ):
        raise ValueError("Suite output must be separate from all inputs")
    output.mkdir(parents=True)
    cases: list[AdaptationCase] = []
    for data_id, (card, layout) in inputs.items():
        data_root = output / data_id
        data_root.mkdir()
        # Preserve exactly the input bytes used for generation.
        raw_card, raw_layout = card.read_bytes(), layout.read_bytes()
        cp, lp = data_root / "card.json", data_root / "layout.json"
        cp.write_bytes(raw_card)
        lp.write_bytes(raw_layout)
        production = generate_project(cp, lp, template, template_manifest, data_root / "production")
        (data_root / "production-manifest.json").write_bytes(
            serialize_contract(production.manifest)
        )
        for size in targets.sizes:
            preview = seed_preview_snapshot(production, size, data_root / size / "source")
            manifest = serialize_contract(preview.manifest)
            (data_root / size / "source-manifest.json").write_bytes(manifest)
            for target in targets.profiles:
                if target.size != size:
                    continue
                key = f"{target.profile_id}\0{target.revision}\0{data_id}"
                cases.append(
                    AdaptationCase(
                        case_id="case_" + hashlib.sha256(key.encode()).hexdigest()[:24],
                        target=target,
                        data_case_id=data_id,
                        source_sha256=hashlib.sha256(manifest).hexdigest(),
                        input_sha256=hashlib.sha256(raw_card).hexdigest(),
                    )
                )
    summary = summarize_adaptation(cases, [], lambda ref: b"")
    # Written last: partial preparation is never presented as a completed plan.
    (output / "matrix.json").write_text(
        json.dumps(
            {
                "previewMode": "explicit_dimension_fixture",
                "cases": [case.model_dump(mode="json", by_alias=True) for case in cases],
                "summary": summary.model_dump(mode="json", by_alias=True),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
    return tuple(cases)
