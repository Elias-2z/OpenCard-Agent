import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from opencard.auth import AuthError, AuthService, User
from opencard.auth.types import Credentials
from opencard.contracts.internal import PortError
from opencard.contracts.io import parse_json
from opencard.library import versions
from opencard.library.routes import register_routes
from opencard.library.types import LibraryError

from .gateway import UserTaskGateway
from .locking import exclusive


def failure(code: str, status: int, retry: int | None = None) -> JSONResponse:
    messages = {
        "INVALID_CREDENTIALS": "用户名或密码错误。",
        "UNAUTHENTICATED": "请重新登录。",
        "USERNAME_TAKEN": "用户名已被使用。",
        "GENERATION_UNAVAILABLE": "生成工具链尚未配置。",
        "RATE_LIMITED": "操作过于频繁，请稍后重试。",
        "TASK_WORKER_BUSY": "生成器忙，请稍后重试。",
        "TASK_NOT_FOUND": "任务不存在。",
        "INVALID_INPUT": "请求格式或字段不正确。",
        "IDEMPOTENCY_CONFLICT": "该提交标识已用于其他输入。",
        "WORK_NOT_FOUND": "作品不存在。",
        "WORK_RESOURCE_UNAVAILABLE": "作品资源暂不可用，请稍后重试。",
        "LIBRARY_UNAVAILABLE": "作品库暂不可用，请稍后重试。",
        "RESOURCE_TOO_LARGE": "资源超过当前下载大小限制。",
        "PREVIEW_NOT_FOUND": "预览不存在。",
        "TREND_PREVIEW_UNSUPPORTED": (
            "此结果暂不适合App折线卡。支持3至7个等间隔时间点、单条数列；"
            "请到作品库查看生成产物。"
        ),
    }
    headers = {"Cache-Control": "no-store"}
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    if retry is not None:
        headers["Retry-After"] = str(retry)
    return JSONResponse(
        {"error": {"code": code, "message": messages.get(code, "操作未完成，请稍后重试。")}},
        status_code=status,
        headers=headers,
    )


class JsonBoundary:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        chunks = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunks.extend(message.get("body", b""))
            if len(chunks) > 16384:
                await failure("BODY_TOO_LARGE", 413)(scope, receive, send)
                return
            if not message.get("more_body", False):
                break
        sent = False

        async def replay() -> Message:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": bytes(chunks), "more_body": False}
            return await receive()

        async def no_store(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", []) if k != b"cache-control"]
                message["headers"] = [*headers, (b"cache-control", b"no-store")]
            await send(message)

        await self.app(scope, replay, no_store)


class Description(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    description: str = Field(min_length=1, max_length=160)


class Cancel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    reason: str = Field(min_length=1, max_length=4096)


async def body(request: Request) -> Any:
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise AuthError("UNSUPPORTED_MEDIA_TYPE", 415)
    try:
        return parse_json(await request.body())
    except (ValueError, UnicodeError):
        raise AuthError("INVALID_INPUT", 422) from None


def create_app(auth: AuthService, gateway: UserTaskGateway) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        with exclusive(gateway.root / ".api-instance.lock"):
            yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(JsonBoundary)

    @app.exception_handler(AuthError)
    async def auth_error(request: Request, exc: AuthError) -> JSONResponse:
        return failure(exc.code, exc.status, exc.retry_after)

    @app.exception_handler(LibraryError)
    async def library_error(request: Request, exc: LibraryError) -> JSONResponse:
        return failure(exc.code, exc.status)

    @app.exception_handler(ValidationError)
    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: Exception) -> JSONResponse:
        return failure("INVALID_INPUT", 422)

    @app.exception_handler(PortError)
    async def port_error(request: Request, exc: PortError) -> JSONResponse:
        status = 404 if exc.code in ("TASK_NOT_FOUND", "ARTIFACT_NOT_FOUND") else 409
        return failure(exc.code, status)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return failure("HTTP_ERROR", exc.status_code)

    @app.exception_handler(Exception)
    async def internal(request: Request, exc: Exception) -> JSONResponse:
        return failure("INTERNAL_ERROR", 500)

    def bearer(request: Request) -> str:
        header = request.headers.get("authorization", "")
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token or " " in token:
            raise AuthError("UNAUTHENTICATED")
        return token

    async def current(request: Request) -> User:
        return await run_in_threadpool(auth.authenticate, bearer(request))

    @app.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/auth/register", status_code=201)
    async def register(request: Request) -> dict[str, object]:
        credentials = Credentials.model_validate(await body(request))
        user = await run_in_threadpool(
            auth.register, credentials, request.client.host if request.client else "local"
        )
        return {"user": user.public()}

    @app.post("/v1/auth/login")
    async def login(request: Request) -> dict[str, object]:
        credentials = Credentials.model_validate(await body(request))
        return await run_in_threadpool(
            auth.login, credentials, request.client.host if request.client else "local"
        )

    @app.get("/v1/auth/me")
    async def me(request: Request) -> dict[str, object]:
        return {"user": (await current(request)).public()}

    @app.post("/v1/auth/logout", status_code=204)
    async def logout(request: Request) -> Response:
        await run_in_threadpool(auth.logout, bearer(request))
        return Response(status_code=204)

    @app.post("/v1/reading-preview")
    def retired() -> JSONResponse:
        return failure("CLIENT_UPGRADE_REQUIRED", 410)

    @app.get("/v1/me/tasks")
    async def recent(
        request: Request, limit: int = 20, before: int | None = None
    ) -> dict[str, object]:
        user = await current(request)
        if (
            not 1 <= limit <= 50
            or (before is not None and before < 1)
            or set(request.query_params) - {"limit", "before"}
        ):
            raise AuthError("INVALID_INPUT", 422)
        service = await run_in_threadpool(gateway.service, user)
        views, cursor = await run_in_threadpool(service.recent, limit, before)
        return {
            "items": [
                {"requestId": v.request_id, "state": v.state, "updatedAt": v.updated_at}
                for v in views
            ],
            "nextCursor": cursor,
        }

    async def submission(request: Request) -> tuple[str, str]:
        value = Description.model_validate(await body(request))
        if not value.description.strip():
            raise AuthError("INVALID_INPUT", 422)
        key = request.headers.get("idempotency-key", "")
        if not re.fullmatch(r"[\x21-\x7e]{1,128}", key):
            raise AuthError("INVALID_INPUT", 422)
        return value.description, key

    @app.post("/v1/tasks")
    async def submit(request: Request) -> JSONResponse:
        user = await current(request)
        description, key = await submission(request)
        view, created = await run_in_threadpool(gateway.submit, user, description, key)
        return JSONResponse(
            {"ownerUserId": user.id, "task": view.model_dump(mode="json", by_alias=True)},
            status_code=201 if created else 200,
        )

    @app.post("/v1/card-tasks")
    async def submit_card(request: Request) -> JSONResponse:
        user = await current(request)
        description, key = await submission(request)
        view, created = await run_in_threadpool(gateway.submit_card, user, description, key)
        return JSONResponse(
            {"ownerUserId": user.id, "task": view.model_dump(mode="json", by_alias=True)},
            status_code=201 if created else 200,
        )

    @app.get("/v1/tasks/{request_id}/delivery")
    async def delivery(request: Request, request_id: str) -> dict[str, object]:
        user = await current(request)
        return await run_in_threadpool(gateway.delivery, user, request_id)

    @app.post("/v1/trend-tasks")
    async def submit_trend(request: Request) -> JSONResponse:
        user = await current(request)
        description, key = await submission(request)
        view, created = await run_in_threadpool(gateway.submit_trend, user, description, key)
        return JSONResponse(
            {"ownerUserId": user.id, "task": view.model_dump(mode="json", by_alias=True)},
            status_code=201 if created else 200,
        )

    @app.get("/v1/tasks/{request_id}/trend-preview")
    async def preview_trend(request: Request, request_id: str) -> dict[str, object]:
        user = await current(request)
        value = await run_in_threadpool(gateway.trend_preview, user, request_id)
        return {"requestId": request_id, "card": value}

    @app.get("/v1/tasks/{request_id}")
    async def get_task(request: Request, request_id: str) -> dict[str, object]:
        user = await current(request)
        service = await run_in_threadpool(gateway.service, user)
        view = await run_in_threadpool(service.get, request_id)
        return {"ownerUserId": user.id, "task": view.model_dump(mode="json", by_alias=True)}

    @app.post("/v1/tasks/{request_id}/run")
    async def run_task(request: Request, request_id: str) -> dict[str, object]:
        user = await current(request)
        # Cancellation of an HTTP request does not abandon the synchronous worker thread.
        view = await run_in_threadpool(gateway.run, user, request_id)
        return {"ownerUserId": user.id, "task": view.model_dump(mode="json", by_alias=True)}

    @app.post("/v1/tasks/{request_id}/cancel")
    async def cancel_task(request: Request, request_id: str) -> dict[str, object]:
        user = await current(request)
        value = Cancel.model_validate(await body(request))
        if not value.reason.strip():
            raise AuthError("INVALID_INPUT", 422)
        service = await run_in_threadpool(gateway.service, user)
        view = await run_in_threadpool(service.cancel, request_id, value.reason)
        return {"ownerUserId": user.id, "task": view.model_dump(mode="json", by_alias=True)}

    @app.get("/v1/tasks/{request_id}/reading-preview")
    async def preview(request: Request, request_id: str) -> dict[str, object]:
        user = await current(request)
        value = await run_in_threadpool(gateway.preview, user, request_id)
        return {"requestId": request_id, "card": value}

    @app.get("/v1/tasks/{request_id}/artifacts/{artifact_id}")
    async def artifact(
        request: Request, request_id: str, artifact_id: str, revision: int = 1
    ) -> Response:
        user = await current(request)
        if revision < 1:
            raise AuthError("INVALID_INPUT", 422)
        service = await run_in_threadpool(gateway.service, user)
        raw = await run_in_threadpool(service.read_artifact, request_id, artifact_id, revision)
        kind = "application/zip" if artifact_id == "source_archive" else "application/octet-stream"
        return Response(content=raw, media_type=kind, headers={"X-Content-Type-Options": "nosniff"})

    @app.post("/v1/works/{work_id}/versions")
    async def revise(request: Request, work_id: str) -> dict[str, object]:
        user = await current(request)
        description, key = await submission(request)
        view = await run_in_threadpool(gateway.revise, user, work_id, description, key)
        return {"requestId": view.request_id, "version": view.version, "state": view.state}

    @app.get("/v1/works/{work_id}/versions")
    async def history(request: Request, work_id: str, before: int | None = None) -> dict[str, Any]:
        library = await run_in_threadpool(gateway.library, await current(request))
        return await run_in_threadpool(versions.history, library, work_id, before)

    @app.get("/v1/works/{work_id}/compare/{other_id}")
    async def compare(request: Request, work_id: str, other_id: str) -> dict[str, Any]:
        library = await run_in_threadpool(gateway.library, await current(request))
        return await run_in_threadpool(versions.compare, library, work_id, other_id)

    @app.post("/v1/works/{work_id}/feedback", status_code=201)
    async def report(request: Request, work_id: str) -> dict[str, Any]:
        library = await run_in_threadpool(gateway.library, await current(request))
        data = versions.Report.model_validate(await body(request))
        return await run_in_threadpool(versions.report, library, work_id, data)

    @app.get("/v1/works/{work_id}/feedback")
    async def reports(request: Request, work_id: str) -> dict[str, Any]:
        library = await run_in_threadpool(gateway.library, await current(request))
        return await run_in_threadpool(versions.reports, library, work_id)

    register_routes(app, current, gateway.library)
    return app
