"""FastAPI application entry point for ClearPlay."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
import os
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.api.v1.environment import get_environment_service
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx

access_logger = logging.getLogger("clearplay.access")


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    if "PYTEST_CURRENT_TEST" not in os.environ:
        env_svc = get_environment_service()

        async def _warmup() -> None:
            # Grounds are now served per geohash cell via the GSI (no full-table cache to warm).
            try:
                await env_svc.station_repo.list_all()
            except Exception:
                pass

        asyncio.create_task(_warmup())
    yield


def create_app() -> FastAPI:
    """Create and configure the modular FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="ClearPlay API",
        version=settings.app_version,
        description="Clear Air Window — cricket ground discovery and environmental evidence API.",
        lifespan=_lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = req_id
        token = request_id_ctx.set(req_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            # Path only: the query string carries user coordinates and must not be logged.
            access_logger.info(
                "%s %s -> %s (%.0f ms)",
                request.method,
                request.url.path,
                response.status_code,
                (time.perf_counter() - started) * 1000,
            )
            return response
        finally:
            request_id_ctx.reset(token)

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()