"""Loopback HTTP adapter for the OpenHarmony app's reading preview."""

from typing import Any
from uuid import uuid4

from opencard.contracts import CardSpec
from opencard.contracts.display import DisplayTargets
from opencard.contracts.tasks import SubmitCommand, TaskService
from opencard.generation.reading_arkts import PAGE_COUNT
from opencard.generation.reading_progress import page_counts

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


def main() -> None:
    from opencard.api.__main__ import main as api_main

    api_main()


if __name__ == "__main__":
    main()
