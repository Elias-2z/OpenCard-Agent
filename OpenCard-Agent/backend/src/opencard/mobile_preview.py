"""Loopback HTTP adapter for the OpenHarmony app's reading preview."""

import argparse
import asyncio
import getpass
import json
import os
from functools import partial
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from uuid import uuid4

from opencard.agents import DeepSeekClient
from opencard.contracts import CardSpec
from opencard.contracts.display import DisplayTargets
from opencard.contracts.internal import PortError, ToolchainConfig
from opencard.contracts.io import parse_json
from opencard.contracts.tasks import SubmitCommand, TaskService
from opencard.generation.reading_arkts import PAGE_COUNT
from opencard.generation.reading_progress import page_counts
from opencard.orchestration.service import LocalTaskService

MAX_BODY = 4096
TITLE_LABELS = {"书名", "书籍名称", "书籍", "阅读书目"}
READ_LABELS = {"阅读进度", "阅读页数", "已读", "已读页数", "已读进度", "页数进度"}
TOTAL_LABELS = {"总页数", "全书页数"}
SUPPORTED_LABELS = TITLE_LABELS | READ_LABELS | TOTAL_LABELS
READING_HINT = (
    "\n手机端目前展示书名和页数。若用户已给出书名和读完/总页数，保留原值，"
    "将书名放在名为「书名」的独立字段，页数用「阅读进度」字段例如 80/200页。"
)


def reading_preview(card: CardSpec) -> dict[str, str | int] | None:
    required = {field for item in card.information if item.required_in for field in item.field_ids}
    if any(
        field.id in required and field.label.strip() not in SUPPORTED_LABELS
        for field in card.data.fields
    ):
        return None
    values = [(field.label.strip(), card.data.sample.get(field.id)) for field in card.data.fields]
    titles = {
        title
        for label, value in values
        if label in TITLE_LABELS
        and isinstance(value, str)
        and (title := value.strip().removeprefix("《").removesuffix("》").strip())
    }
    ratios = {
        (int(pair[0]), int(pair[1]))
        for label, value in values
        if label in READ_LABELS and (pair := page_counts(value))
    }
    read = {
        int(match[1])
        for label, value in values
        if label in READ_LABELS
        and isinstance(value, str)
        and (match := PAGE_COUNT.fullmatch(value.strip()))
    }
    total = {
        int(match[1])
        for label, value in values
        if label in TOTAL_LABELS
        and isinstance(value, str)
        and (match := PAGE_COUNT.fullmatch(value.strip()))
    }
    if len(titles) != 1 or len(ratios) > 1 or len(read) > 1 or len(total) > 1:
        return None
    if ratios:
        ((completed, whole),) = ratios
        if (read and read != {completed}) or (total and total != {whole}):
            return None
    elif read and total:
        (completed,), (whole,) = read, total
    else:
        return None
    (title,) = titles
    if (
        not title.isprintable()
        or "《" in title
        or "》" in title
        or len(title.encode("utf-16-le")) > 48
        or not 0 <= completed <= whole <= 999999
        or whole == 0
    ):
        return None
    return {"title": title, "completed": completed, "total": whole}


async def generate_preview(
    service: TaskService, targets: DisplayTargets, description: str
) -> tuple[int, dict[str, Any]]:
    first = service.submit(
        SubmitCommand(
            description=description.strip() + READING_HINT,
            idempotency_key=uuid4().hex,
            sizes=list(targets.sizes),
            display_targets=targets,
            max_model_calls=2,
            max_active_seconds=150,
        )
    )
    task = await service.advance(first.request_id)
    identity = {"requestId": task.request_id}
    if task.state != "COMPLETED" or not any(
        item.check_id == "build" and item.status == "PASS" for item in task.checks
    ):
        if task.pending_questions:
            return 422, {**identity, "message": task.pending_questions[0].question}
        return 502, {**identity, "message": "工作流未完成，请检查 Mac 端任务记录。"}
    card = CardSpec.model_validate_json(service.read_artifact(task.request_id, "card_spec"))
    result = reading_preview(card)
    if result is None:
        return 422, {**identity, "message": "当前预览支持带书名、已读页数和总页数的阅读卡。"}
    return 200, {**identity, "card": result}


class PreviewHandler(BaseHTTPRequestHandler):
    def __init__(
        self, *args: Any, service: TaskService, targets: DisplayTargets, **kwargs: Any
    ) -> None:
        self.service, self.targets = service, targets
        super().__init__(*args, **kwargs)

    def setup(self) -> None:
        self.request.settimeout(8)
        super().setup()

    def respond(self, code: int, value: dict[str, Any]) -> None:
        raw = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self) -> None:
        if self.path != "/v1/reading-preview":
            self.respond(404, {"message": "接口不存在。"})
            return
        if self.headers.get_content_type() != "application/json" or self.headers.get("Origin"):
            self.respond(415, {"message": "仅接受 App 的 JSON 请求。"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                raise ValueError
            value = parse_json(self.rfile.read(length))
            description = value.get("description") if isinstance(value, dict) else None
            if not isinstance(description, str) or not 0 < len(description.strip()) <= 160:
                raise ValueError
        except (ValueError, OSError):
            self.respond(400, {"message": "请输入 1 到 160 字的卡片需求。"})
            return
        try:
            status, payload = asyncio.run(generate_preview(self.service, self.targets, description))
        except PortError:
            status, payload = 502, {"message": "工作流未完成，请检查 Mac 端配置。"}
        self.respond(status, payload)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8812)
    args = parser.parse_args()
    root = args.project_root.resolve()
    examples = root / "backend/examples"
    sdk_root = Path(os.environ.get("OPENCARD_SDK_ROOT", Path.home() / "Library/OpenHarmony/Sdk"))
    contents = Path(
        os.environ.get("OPENCARD_DEVECO_CONTENTS", "/Applications/DevEco-Studio.app/Contents")
    )
    key = os.environ.get("DEEPSEEK_API_KEY") or getpass.getpass("DeepSeek API 密钥：")
    if not key.strip():
        parser.error("需要配置 DeepSeek API 密钥")
    targets = DisplayTargets.model_validate_json(
        (examples / "display-targets-three-sizes.json").read_bytes()
    )
    service = LocalTaskService(
        args.task_root,
        profile=examples / "profile-static-three-sizes.json",
        template=root / "examples/baseline-card",
        template_manifest=root / "schemas/examples/v0.1/source-manifest.json",
        client_factory=lambda: DeepSeekClient(key),
        config=ToolchainConfig(contents, sdk_root),
    )
    with HTTPServer(
        ("127.0.0.1", args.port), partial(PreviewHandler, service=service, targets=targets)
    ) as server:
        print(f"OpenCard Studio adapter listening on 127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == "__main__":
    main()
