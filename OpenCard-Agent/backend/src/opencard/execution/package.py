"""Inspect the actual HAP, not a source declaration of success."""

import json
import zipfile
from pathlib import Path

from opencard.contracts.internal import PortError


def verify_hap(hap: Path, workspace: Path) -> None:
    if not hap.is_file() or hap.is_symlink() or not hap.resolve().is_relative_to(workspace):
        raise PortError("HAP_MISSING", "No new HAP in isolated workspace")
    for parent in hap.parents:
        if parent == workspace:
            break
        if parent.is_symlink():
            raise PortError("UNSAFE_PATH", "Symlinked HAP output")
    if hap.stat().st_size > 64 * 1024 * 1024:
        raise PortError("HAP_TOO_LARGE", "HAP exceeds supported size")
    try:
        source = json.loads((workspace / "AppScope/app.json5").read_text())["app"]
        expected = json.loads(
            (workspace / "entry/src/main/resources/base/profile/form_config.json").read_text()
        )["forms"]
        with zipfile.ZipFile(hap) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)) or len(names) > 10000:
                raise ValueError("Invalid archive entries")
            if sum(e.file_size for e in archive.infolist()) > 64 * 1024 * 1024:
                raise ValueError("Unpacked size exceeds supported limit")
            data = json.loads(archive.read("module.json"))
            app = data["app"]
            if (
                app["compileSdkType"],
                app["compileSdkVersion"],
                app["minAPIVersion"],
                app["targetAPIVersion"],
                app["bundleName"],
            ) != ("OpenHarmony", "6.0.0.47", 20, 20, source["bundleName"]):
                raise ValueError("Package target differs from expected target")
            if not expected:
                raise ValueError("No card definitions")
            if not any(
                e["type"] == "form"
                and any(
                    m["name"] == "ohos.extension.form"
                    and m.get("resource") == "$profile:form_config"
                    for m in e.get("metadata", [])
                )
                for e in data["module"]["extensionAbilities"]
            ):
                raise ValueError("Missing form registration")
            if not archive.read("ets/widgets.abc"):
                raise ValueError("Missing card bytecode")
            forms = json.loads(archive.read("resources/base/profile/form_config.json"))["forms"]
            keys = ("name", "src", "uiSyntax", "isDynamic", "supportDimensions", "defaultDimension")
            if [[f.get(k) for k in keys] for f in forms] != [
                [f.get(k) for k in keys] for f in expected
            ]:
                raise ValueError("Package form configuration differs from generated source")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile) as exc:
        raise PortError("INVALID_HAP", "HAP failed service-card package verification") from exc
