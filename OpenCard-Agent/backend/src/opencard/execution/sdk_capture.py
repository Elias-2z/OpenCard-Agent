"""Bounded Windows SDK Previewer capture using its loopback image stream."""

import base64
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

from opencard.contracts.display import TargetDisplayProfile
from opencard.contracts.internal import PortError, ToolchainConfig
from opencard.orchestration.manual_preview import validate_png

from .hvigor import _runtime_paths, _tool_environment
from .process import LocalProcessRunner


def _preview_abc(hap: Path, config: ToolchainConfig, deadline: float) -> Path:
    """Compile the controlled @Preview copy with the SDK's normal, finite worker."""
    import asyncio

    workspace = hap.parents[5]
    abc = workspace / "entry/.preview/default/intermediates/loader_out/default/ets/modules.abc"
    marker = workspace / "preview-compile-complete.json"
    if abc.is_file() and marker.is_file():
        if (
            hashlib.sha256(abc.read_bytes()).hexdigest()
            == json.loads(marker.read_bytes())["sha256"]
        ):
            return abc
    node, java = _runtime_paths(config.deveco_contents)
    env = _tool_environment()
    env["JAVA_HOME"] = str(java.parent.parent)
    env["OHOS_SDK_HOME"] = str(config.sdk_root)
    env["PATH"] = os.pathsep.join([str(node.parent), str(java.parent), env.get("PATH", "")])
    command = [
        str(node),
        str(config.deveco_contents / "tools/hvigor/bin/hvigorw.js"),
        "--mode",
        "module",
        "-p",
        "product=default",
        "-p",
        "module=entry@default",
        "-p",
        "buildMode=debug",
        "-p",
        "buildRoot=.preview",
        "-p",
        "previewMode=true",
        "-p",
        "previewer.replace.page=widget/pages/WidgetCard",
        "-p",
        "compileHspDependencies=true",
        "-p",
        "mainModule=OpenCardCapture",
        "PreviewBuild",
        "--offline",
        "--no-daemon",
    ]
    log = workspace / "preview-compile.log"
    outcome = asyncio.run(
        LocalProcessRunner().run(
            command, workspace, env, log, max(0.1, min(90, deadline - time.monotonic())), None
        )
    )
    if outcome.exit_code != 0 or outcome.stop_reason or not abc.is_file():
        raise PortError("SDK_PREVIEW_COMPILE_FAILED", "Controlled component preview compile failed")
    compiled = abc.read_bytes()
    if b"storePreviewComponents" not in compiled or b"WidgetCard" not in compiled:
        raise PortError("SDK_PREVIEW_COMPONENT_MISSING", "SDK component registry is missing")
    marker.write_text(json.dumps({"sha256": hashlib.sha256(compiled).hexdigest()}))
    return abc


class _ControlPipe:
    """Drain the SDK command notifications without an IDE or desktop frontend."""

    def __init__(self) -> None:
        import _winapi

        self.name = "opencard_" + os.urandom(12).hex()
        self.handle = _winapi.CreateNamedPipe(
            "\\\\.\\pipe\\" + self.name + "_commandPipe",
            3,
            4 | 2 | 1,
            1,
            65536,
            65536,
            0,
            0,
        )
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._drain, daemon=True)
        self.thread.start()

    def __enter__(self) -> "_ControlPipe":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _drain(self) -> None:
        import _winapi

        while not self.stop.wait(0.02):
            try:
                _winapi.ConnectNamedPipe(self.handle)
            except OSError:
                pass
            try:
                available = _winapi.PeekNamedPipe(self.handle, 0)[-2]
                if available:
                    _winapi.ReadFile(self.handle, min(available, 65536))
            except OSError:
                pass

    def close(self) -> None:
        import _winapi

        self.stop.set()
        self.thread.join(timeout=1)
        _winapi.CloseHandle(self.handle)

    def load_card(self, width: int, height: int) -> None:
        import _winapi

        command = {
            "version": "1.0.1",
            "command": "LoadDocument",
            "type": "set",
            "args": {
                "url": "widget/pages/WidgetCard",
                "className": "WidgetCard",
                "previewParam": {
                    "width": width,
                    "height": height,
                    "dpi": 160,
                    "locale": "zh_CN",
                    "colorMode": "light",
                    "orientation": "portrait",
                    "deviceType": "phone",
                },
            },
        }
        _winapi.WriteFile(self.handle, json.dumps(command).encode() + b"\0")


def _read(sock: socket.socket, length: int, deadline: float) -> bytes:
    content = bytearray()
    while len(content) < length:
        sock.settimeout(max(0.01, min(1, deadline - time.monotonic())))
        if time.monotonic() >= deadline:
            raise TimeoutError("SDK capture deadline")
        try:
            chunk = sock.recv(length - len(content))
        except TimeoutError:
            continue
        if not chunk:
            raise ValueError("SDK image stream closed")
        content.extend(chunk)
    return bytes(content)


def _frame(sock: socket.socket, deadline: float) -> bytes:
    content = bytearray()
    while True:
        first, second = _read(sock, 2, deadline)
        size = second & 127
        if second & 128:
            raise ValueError("Masked SDK server frame")
        if size == 126:
            size = struct.unpack("!H", _read(sock, 2, deadline))[0]
        elif size == 127:
            size = struct.unpack("!Q", _read(sock, 8, deadline))[0]
        if size + len(content) > 8 * 1024 * 1024:
            raise ValueError("SDK image exceeds capture limit")
        data = _read(sock, size, deadline)
        opcode = first & 15
        if opcode == 8:
            raise ValueError("SDK closed image stream")
        if opcode == 9:
            if size > 125:
                raise ValueError("Invalid SDK ping")
            mask = os.urandom(4)
            sock.sendall(
                bytes([0x8A, 0x80 | size])
                + mask
                + bytes(value ^ mask[index % 4] for index, value in enumerate(data))
            )
            continue
        if opcode not in (0, 2):
            raise ValueError("Expected binary SDK image")
        content.extend(data)
        if first & 128:
            return bytes(content)


def capture(
    hap: Path,
    target: TargetDisplayProfile,
    config: ToolchainConfig,
    folder: Path,
    *,
    seconds: float = 120,
) -> bytes:
    """No model, desktop controller or emulator. SDK renders in its hidden surface."""
    if sys.platform != "win32":
        raise PortError("SDK_CAPTURE_PLATFORM_UNSUPPORTED", "Windows capture adapter required")
    if (
        target.provenance != "sdk_previewer"
        or target.runtime_os != "OpenHarmony"
        or target.api_version != 20
        or target.host != "Previewer"
    ):
        raise PortError("SDK_CAPTURE_TARGET_UNSUPPORTED", "Pinned Previewer target required")
    width, height = int(target.width_vp), int(target.height_vp)
    if (width, height) != (target.width_vp, target.height_vp) or width * height > 4_000_000:
        raise PortError("SDK_CAPTURE_VIEWPORT_UNSUPPORTED", "Bounded integer vp target required")
    executable = config.sdk_root / "20/previewer/common/bin/Previewer.exe"
    if not executable.is_file():
        raise PortError("SDK_CAPTURE_UNAVAILABLE", "Pinned SDK Previewer is missing")
    deadline = time.monotonic() + seconds
    folder.mkdir()  # A failed attempt is retained and never reused as a success.
    preview_abc = _preview_abc(hap, config, deadline)
    with zipfile.ZipFile(hap) as archive:
        if sum(item.file_size for item in archive.infolist()) > 64 * 1024 * 1024:
            raise ValueError("SDK input package exceeds limit")
        for name in archive.namelist():
            if name in ("module.json", "resources.index") or name.startswith(
                ("ets/", "resources/")
            ):
                dest = folder / name
                if not dest.resolve().is_relative_to(folder.resolve()):
                    raise ValueError("Unsafe SDK package entry")
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(archive.read(name))
    shutil.copyfile(preview_abc, folder / "ets/modules.abc")
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    control = _ControlPipe()
    command = [
        str(executable),
        "-j",
        str(folder / "ets"),
        "-arp",
        str(folder),
        "-s",
        control.name,
        "-n",
        "OpenCardCapture",
        "-d",
        "-abp",
        "ets/entryability/EntryAbility",
        "-abn",
        "EntryAbility",
        "-lws",
        str(port),
        "-or",
        str(width),
        str(height),
        "-cr",
        str(width),
        str(height),
        "-device",
        "phone",
        "-shape",
        "rect",
        "-pm",
        "Stage",
        "-url",
        "widget/pages/WidgetCard",
        "-card",
        "true",
        "-refresh",
        "region",
        "-sd",
        "160",
        "-sm",
        "dynamic",
        "-cm",
        "light",
        "-l",
        "zh_CN",
    ]
    deadline = min(deadline, time.monotonic() + 30)
    startup = subprocess.STARTUPINFO()
    startup.dwFlags = subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    with control, (folder / "renderer.log").open("wb") as log:
        process = subprocess.Popen(
            command,
            cwd=executable.parent,
            env=_tool_environment(),
            stdout=log,
            stderr=log,
            startupinfo=startup,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            connection = None
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise PortError("SDK_RENDERER_EXITED", "SDK renderer exited before capture")
                try:
                    connection = socket.create_connection(("127.0.0.1", port), timeout=0.2)
                    break
                except OSError:
                    time.sleep(0.1)
            if connection is None:
                raise TimeoutError("SDK image port deadline")
            with connection as sock:
                key = base64.b64encode(os.urandom(16)).decode()
                request = (
                    f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\n"
                    f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                    "Sec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: ws\r\n\r\n"
                )
                sock.sendall(request.encode())
                headers = bytearray()
                while not headers.endswith(b"\r\n\r\n") and len(headers) < 8192:
                    headers.extend(_read(sock, 1, deadline))
                accept = base64.b64encode(
                    hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()
                )
                if b" 101 " not in headers.split(b"\r\n", 1)[0] or accept not in headers:
                    raise ValueError("SDK WebSocket handshake rejected")
                _frame(sock, deadline)  # Initial application page is never card evidence.
                control.load_card(width, height)
                while True:
                    frame = _frame(sock, deadline)
                    if len(frame) >= 40 and struct.unpack_from(">H", frame, 20)[0] == 4:
                        break  # SDK's completed LoadDocument frame.
            if len(frame) < 42 or frame[40:42] != b"\xff\xd8":
                raise ValueError("Unsupported SDK image protocol")
            (folder / "stream-frame.bin").write_bytes(frame)
            if struct.unpack_from(">III", frame) != (0x12345678, width, height):
                raise ValueError("SDK image viewport differs from target")
            (folder / "capture.jpg").write_bytes(frame[40:])
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
    # Windows' installed image codec converts the SDK JPEG bytes to PNG losslessly.
    script = (
        "Add-Type -AssemblyName System.Drawing\n"
        "$image=[System.Drawing.Image]::FromFile((Join-Path $pwd 'capture.jpg'))\n"
        "try {$image.Save((Join-Path $pwd 'capture.png'),"
        "[System.Drawing.Imaging.ImageFormat]::Png)} finally {$image.Dispose()}"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        cwd=folder,
        env=_tool_environment(),
        capture_output=True,
        timeout=10,
        creationflags=subprocess.CREATE_NO_WINDOW,
        startupinfo=startup,
    )
    if result.returncode:
        raise PortError("SDK_IMAGE_CONVERSION_FAILED", "SDK image conversion failed")
    png = (folder / "capture.png").read_bytes()
    validate_png(png)
    if struct.unpack_from(">II", png, 16) != (width, height):
        raise ValueError("Converted PNG dimensions differ")
    return png
