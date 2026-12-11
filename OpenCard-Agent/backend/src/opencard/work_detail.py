"""Local work detail page backed by the durable task service."""

import argparse
import asyncio
import hashlib
import io
import json
import re
import zipfile
from collections import defaultdict
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast
from urllib.parse import parse_qs, urlsplit

from pydantic import ValidationError

from opencard.agents import DeepSeekClient
from opencard.contracts import CardSpec, LayoutSpec
from opencard.contracts.adaptation import PreviewObservation
from opencard.contracts.base import ArtifactRef, Size
from opencard.contracts.feedback import FeedbackDraft
from opencard.contracts.internal import PortError, ToolchainConfig
from opencard.contracts.io import parse_json
from opencard.contracts.tasks import ModifyCommand, TaskView
from opencard.generation.static import UI
from opencard.orchestration import LocalTaskService
from opencard.validation.source_display import source_text_by_size

ASSETS = Path(__file__).with_name("work_ui")
VERSION_PATH = re.compile(
    r"/api/versions/(?P<request>req_[0-9a-f]{32})(?:/(?P<action>feedback|modify|advance|image))?"
)
STATIC_FILES = {
    "/": ("index.html", "text/html"),
    "/app.css": ("app.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}


def _parent(view: TaskView) -> str | None:
    return view.modify_of_request_id or view.retry_of_request_id


def _summary(view: TaskView, description: str) -> dict[str, Any]:
    return {
        "requestId": view.request_id,
        "parentId": _parent(view),
        "version": view.version,
        "state": view.state,
        "description": description,
    }


def _screenshots(service: LocalTaskService, view: TaskView) -> list[dict[str, Any]]:
    images = []
    for report in service.preview_reports(view.request_id):
        for ref in report.observations:
            observation = PreviewObservation.model_validate_json(
                service.read_artifact(view.request_id, ref.artifact_id, ref.revision)
            )
            screenshot = observation.screenshot
            target = observation.case.target
            if (
                screenshot is None
                or observation.execution_kind == "test"
                or observation.render_status != "PASS"
            ):
                continue
            images.append(
                {
                    "size": target.size,
                    "width": target.width_vp,
                    "height": target.height_vp,
                    "dataCase": observation.case.data_case_id,
                    "sha256": screenshot.sha256,
                    "url": f"/api/versions/{view.request_id}/image?sha256={screenshot.sha256}",
                    "ref": screenshot,
                }
            )
    return images


def _source_preview(
    service: LocalTaskService, view: TaskView, layout: LayoutSpec
) -> dict[Size, list[str]]:
    archive = max(
        (ref for ref in view.latest_artifacts if ref.kind == "source_archive"),
        key=lambda ref: ref.revision,
        default=None,
    )
    if archive is None:
        return {}
    payload = service.read_artifact(view.request_id, archive.artifact_id, archive.revision)
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as source:
            if source.getinfo(UI).file_size <= 1024 * 1024:
                return source_text_by_size(layout, source.read(UI))
    except (KeyError, ValueError, zipfile.BadZipFile):
        pass
    return {}


def _detail(service: LocalTaskService, request_id: str) -> dict[str, Any]:
    view = service.get(request_id)
    root_id = service.lineage(request_id).nodes[0].request_id
    records = service.list_work_requests()
    descriptions = {item.request_id: command.description for item, command in records}
    children: dict[str, list[str]] = defaultdict(list)
    for item, _ in records:
        if (parent := _parent(item)) is not None:
            children[parent].append(item.request_id)
    family = {root_id}
    pending = [root_id]
    while pending:
        for child in children[pending.pop()]:
            if child not in family:
                family.add(child)
                pending.append(child)

    layout_ref = max(
        (ref for ref in view.latest_artifacts if ref.kind == "layout_spec"),
        key=lambda ref: ref.revision,
        default=None,
    )
    layout = card = None
    if layout_ref:
        layout = LayoutSpec.model_validate_json(
            service.read_artifact(request_id, layout_ref.artifact_id, layout_ref.revision)
        )
        ref = layout.card_spec_ref
        raw_card = service.read_artifact(request_id, ref.artifact_id, ref.revision)
        if hashlib.sha256(raw_card).hexdigest() != ref.sha256:
            raise PortError("ARTIFACT_HASH_MISMATCH", "Layout input does not match this version")
        card = CardSpec.model_validate_json(raw_card)
    return {
        "rootId": root_id,
        "task": view.model_dump(mode="json", by_alias=True),
        "description": descriptions[request_id],
        "versions": [
            _summary(item, command.description)
            for item, command in records
            if item.request_id in family
        ],
        "editable": not view.cancel_requested
        and view.state in {"COMPLETED", "BLOCKED_ENVIRONMENT"}
        and {"card_spec", "layout_spec", "source_manifest"}
        <= {ref.kind for ref in view.latest_artifacts},
        "layout": layout.model_dump(mode="json", by_alias=True) if layout else None,
        "layoutRef": layout_ref.model_dump(mode="json", by_alias=True) if layout_ref else None,
        "sourceText": _source_preview(service, view, layout) if layout else {},
        "sample": card.data.sample if card else None,
        "title": card.title if card else None,
        "screenshots": [
            {key: value for key, value in image.items() if key != "ref"}
            for image in _screenshots(service, view)
        ],
        "feedback": [
            item.model_dump(mode="json", by_alias=True) for item in service.feedback(request_id)
        ],
    }


class WorkHandler(BaseHTTPRequestHandler):
    def __init__(self, *args: Any, service: LocalTaskService, **kwargs: Any) -> None:
        self.service = service
        super().__init__(*args, **kwargs)

    def _respond(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self'; object-src 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, result: Any) -> None:
        self._respond(
            status,
            json.dumps(result, ensure_ascii=False).encode("utf-8"),
            "application/json; charset=utf-8",
        )

    def _valid_host(self) -> bool:
        host = self.headers.get("Host", "")
        port = cast(ThreadingHTTPServer, self.server).server_port
        if host in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            return True
        self._json(403, {"code": "LOCAL_HOST_REQUIRED"})
        return False

    def _error(self, error: Exception) -> None:
        if isinstance(error, PortError):
            status = 404 if error.code in {"TASK_NOT_FOUND", "ARTIFACT_NOT_FOUND"} else 409
            self._json(status, {"code": error.code, "message": str(error)})
        else:
            self._json(400, {"code": "INVALID_INPUT", "message": "请检查输入内容。"})

    def do_GET(self) -> None:
        if not self._valid_host():
            return
        url = urlsplit(self.path)
        match = VERSION_PATH.fullmatch(url.path)
        try:
            if url.path in STATIC_FILES:
                filename, mime = STATIC_FILES[url.path]
                self._respond(200, (ASSETS / filename).read_bytes(), f"{mime}; charset=utf-8")
            elif url.path == "/api/works":
                self._json(
                    200,
                    [
                        _summary(view, command.description)
                        for view, command in self.service.list_work_requests()
                        if not _parent(view)
                    ],
                )
            elif match and match["action"] is None:
                self._json(200, _detail(self.service, match["request"]))
            elif match and match["action"] == "image":
                self._image(match["request"], parse_qs(url.query).get("sha256", [""])[0])
            else:
                self._json(404, {"code": "NOT_FOUND"})
        except (PortError, ValidationError, ValueError) as error:
            self._error(error)

    def _image(self, request_id: str, sha256: str) -> None:
        view = self.service.get(request_id)
        for image in _screenshots(self.service, view):
            if image["sha256"] == sha256:
                ref = cast(ArtifactRef, image["ref"])
                payload = self.service.read_artifact(request_id, ref.artifact_id, ref.revision)
                if payload.startswith(b"\x89PNG\r\n\x1a\n"):
                    self._respond(200, payload, "image/png")
                    return
                if payload.startswith(b"\xff\xd8\xff"):
                    self._respond(200, payload, "image/jpeg")
                    return
        self._json(404, {"code": "PREVIEW_IMAGE_NOT_FOUND"})

    def do_POST(self) -> None:
        if not self._valid_host():
            return
        origin = self.headers.get("Origin")
        if origin != f"http://{self.headers['Host']}":
            self._json(403, {"code": "LOCAL_ORIGIN_REQUIRED"})
            return
        match = VERSION_PATH.fullmatch(urlsplit(self.path).path)
        if not match or match["action"] not in {"modify", "feedback", "advance"}:
            self._json(404, {"code": "NOT_FOUND"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 0 < length <= 65536:
                raise ValueError
            data = parse_json(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError
            request_id, action = match["request"], match["action"]
            if action == "feedback":
                draft = FeedbackDraft.model_validate(data)
                if draft.size is None:
                    raise ValueError
                ref = self.service.add_feedback(request_id, draft)
                raw = self.service.read_artifact(request_id, ref.artifact_id, ref.revision)
                self._respond(201, raw, "application/json; charset=utf-8")
                return
            if action == "modify":
                task = self.service.modify(request_id, ModifyCommand.model_validate(data))
            else:
                if data:
                    raise ValueError
                task = asyncio.run(self.service.advance(request_id))
            self._json(
                201 if action == "modify" else 200, task.model_dump(mode="json", by_alias=True)
            )
        except (PortError, ValidationError, ValueError) as error:
            self._error(error)


def make_work_server(service: LocalTaskService, port: int) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), partial(WorkHandler, service=service))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8813)
    parser.add_argument("--deveco-contents", type=Path)
    parser.add_argument("--sdk-root", type=Path)
    args = parser.parse_args()
    if (args.deveco_contents is None) != (args.sdk_root is None):
        parser.error("--deveco-contents and --sdk-root must be provided together")
    root = args.project_root.resolve()
    service = LocalTaskService(
        args.task_root,
        profile=root / "backend/examples/profile-static-three-sizes.json",
        template=root / "examples/baseline-card",
        template_manifest=root / "schemas/examples/v0.1/source-manifest.json",
        client_factory=DeepSeekClient.from_env,
        config=ToolchainConfig(args.deveco_contents, args.sdk_root) if args.sdk_root else None,
    )
    with make_work_server(service, args.port) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
