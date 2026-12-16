import hashlib
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from opencard.auth import User

from .previews import image, preview
from .service import LibraryService
from .types import LibraryError


def register_routes(
    app: FastAPI,
    current: Callable[[Request], Awaitable[User]],
    factory: Callable[[User], LibraryService],
) -> None:
    def query_keys(request: Request, allowed: set[str]) -> None:
        if set(request.query_params) - allowed or any(
            len(request.query_params.getlist(k)) != 1 for k in request.query_params
        ):
            raise LibraryError("INVALID_INPUT", 422)

    @app.get("/v1/me/works")
    async def works(
        request: Request, q: str = "", limit: int = 20, cursor: str | None = None
    ) -> dict[str, object]:
        user = await current(request)
        query_keys(request, {"q", "limit", "cursor"})
        library = await run_in_threadpool(factory, user)
        return await run_in_threadpool(library.page, q, limit, cursor)

    @app.get("/v1/works/{work_id}")
    async def detail(request: Request, work_id: str) -> dict[str, object]:
        user = await current(request)
        query_keys(request, set())
        library = await run_in_threadpool(factory, user)
        work = await run_in_threadpool(library.get, work_id)
        return await run_in_threadpool(library.detail, work)

    @app.get("/v1/works/{work_id}/previews")
    async def previews(
        request: Request, work_id: str, size: str | None = None
    ) -> dict[str, object]:
        user = await current(request)
        query_keys(request, {"size"})
        library = await run_in_threadpool(factory, user)
        work = await run_in_threadpool(library.get, work_id)
        return await run_in_threadpool(
            preview, library, work, size if size is not None else work.sizes[0]
        )

    @app.get("/v1/works/{work_id}/previews/{preview_id}/content")
    async def capture(request: Request, work_id: str, preview_id: str) -> Response:
        user = await current(request)
        query_keys(request, set())
        library = await run_in_threadpool(factory, user)
        work = await run_in_threadpool(library.get, work_id)
        raw = await run_in_threadpool(image, library, work, preview_id)
        return Response(
            raw,
            media_type="image/png",
            headers={
                "X-Content-SHA256": hashlib.sha256(raw).hexdigest(),
                "X-Content-Type-Options": "nosniff",
            },
        )

    @app.get("/v1/works/{work_id}/source")
    async def source(request: Request, work_id: str) -> Response:
        user = await current(request)
        query_keys(request, set())
        library = await run_in_threadpool(factory, user)
        work = await run_in_threadpool(library.get, work_id)
        raw = await run_in_threadpool(library.source, work)
        return Response(
            raw,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="OpenCard-{work.work_id}.zip"',
                "X-Content-SHA256": work.refs["source_archive"].sha256,
                "X-Content-Type-Options": "nosniff",
            },
        )


    @app.get("/v1/works/{work_id}/hap")
    async def hap(request: Request, work_id: str) -> Response:
        user = await current(request)
        query_keys(request, set())
        library = await run_in_threadpool(factory, user)
        work = await run_in_threadpool(library.get, work_id)
        raw = await run_in_threadpool(library.source, work, "hap")
        return Response(
            raw, media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="OpenCard-{work.work_id}.hap"',
                "X-Content-SHA256": work.refs["hap"].sha256,
                "X-Content-Type-Options": "nosniff",
            },
        )
