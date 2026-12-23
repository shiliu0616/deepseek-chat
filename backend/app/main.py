import asyncio
from contextlib import asynccontextmanager, suppress
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.db.session import engine
from app.services.chat_service import cancel_all_streams, stale_cleanup_loop

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop_event = asyncio.Event()
    cleanup_task = asyncio.create_task(stale_cleanup_loop(stop_event))
    try:
        yield
    finally:
        cancel_all_streams()
        stop_event.set()
        cleanup_task.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup_task
        await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="DeepSeek Chat API",
        version=settings.app_version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = rid
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > 65536:
            from fastapi.responses import JSONResponse

            from app.core.errors import error_body

            return JSONResponse(
                status_code=413,
                content=error_body("PAYLOAD_TOO_LARGE", "请求体过大", rid),
            )
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
