"""Explicit preview-only dimension seeding; never changes production sources."""

import hashlib
import json
import re
import shutil
from pathlib import Path

from opencard.contracts.artifacts import SourceFile
from opencard.contracts.base import Size
from opencard.contracts.internal import WorkspaceSnapshot
from opencard.generation.static import UI, verify_snapshot


def seed_preview_snapshot(
    source: WorkspaceSnapshot,
    size: Size,
    output: Path,
    *,
    lock_size: bool = False,
    component_preview: bool = False,
    seed_size: bool = True,
) -> WorkspaceSnapshot:
    """Copy a verified multi-size snapshot with a fixed LocalStorage default.

    Previewer does not execute onAddForm. With lock_size it offers only the matching
    viewport tab. The default preserves the byte identity of existing evidence copies.
    component_preview adds only the SDK component registry annotation to this copy;
    seed_size=False preserves a single-size production component's existing state.
    """
    verify_snapshot(source)
    dimension = {"2x2": 2, "2x4": 3, "4x4": 4}[size]
    form_path = "entry/src/main/resources/base/profile/form_config.json"
    config = json.loads((source.path / form_path).read_text())
    form = config["forms"][0]
    dimension_label = size.replace("x", "*")
    if dimension_label not in form["supportDimensions"]:
        raise ValueError("Preview size is not registered")
    if output.exists() or output.is_symlink():
        raise ValueError("Preview output must be new")
    if output.resolve().is_relative_to(source.path.resolve()):
        raise ValueError("Preview output must be separate from source")
    pattern = r"(@LocalStorageProp\('dimension'\) dimension: number = )[234](;)"
    text = (source.path / UI).read_text()
    if seed_size:
        text, count = re.subn(pattern, rf"\g<1>{dimension}\2", text)
        if count != 1:
            raise ValueError("Expected generated multi-size dimension anchor")
    if component_preview:
        if "@Preview" in text or text.count("@Component") != 1:
            raise ValueError("Expected one generated component without preview annotations")
        text = text.replace("@Component", "@Preview\n@Component", 1)
    files = {f.path: (source.path / f.path).read_bytes() for f in source.manifest.files}
    files[UI] = text.encode()
    generated = {UI}
    if lock_size:
        form["supportDimensions"] = [dimension_label]
        form["defaultDimension"] = dimension_label
        files[form_path] = (json.dumps(config, ensure_ascii=False, indent=2) + "\n").encode()
        generated.add(form_path)
    output.mkdir(parents=True)
    try:
        for name, content in files.items():
            target = output / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        manifest = source.manifest.model_copy(
            update={
                "manifest_id": "preview_source",
                "files": [
                    SourceFile(
                        path=f.path,
                        sha256=hashlib.sha256(files[f.path]).hexdigest(),
                        bytes=len(files[f.path]),
                        owner="generator" if f.path in generated else f.owner,
                    )
                    for f in source.manifest.files
                ],
            }
        )
        result = WorkspaceSnapshot(output, manifest)
        verify_snapshot(result)
        return result
    except BaseException:
        shutil.rmtree(output)
        raise
