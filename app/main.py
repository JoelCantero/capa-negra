import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.agent.graph import AgentRuntime
from app.api.routes import router
from app.bootstrap import RuntimeResources, build_runtime
from app.config import Settings, get_settings
from app.errors import AgentServiceError
from app.observability import configure_logging, request_id_context

LOGGER = logging.getLogger(__name__)
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def create_app(
    *,
    runtime: AgentRuntime | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    resources: RuntimeResources | None = None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        nonlocal resources
        active_settings = settings or get_settings()
        configure_logging(active_settings.log_level)
        app.state.settings = active_settings
        if runtime is None:
            resources = build_runtime(active_settings)
            app.state.runtime = resources.runtime
        else:
            app.state.runtime = runtime
        LOGGER.info("application_started")
        try:
            yield
        finally:
            if resources is not None:
                await resources.close()
            LOGGER.info("application_stopped")

    app = FastAPI(
        title="Capa Negra",
        version="0.1.0",
        description="LangGraph agent API for Club Tiempo Libre knowledge",
        lifespan=lifespan,
    )
    app.include_router(router)

    @app.middleware("http")
    async def request_observability(request: Request, call_next):  # type: ignore[no-untyped-def]
        incoming_request_id = request.headers.get("x-request-id", "")
        request_id = (
            incoming_request_id
            if REQUEST_ID_PATTERN.fullmatch(incoming_request_id)
            else str(uuid4())
        )
        token = request_id_context.set(request_id)
        started_at = perf_counter()
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            LOGGER.info(
                "request_completed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": round((perf_counter() - started_at) * 1_000, 2),
                },
            )
            return response
        finally:
            request_id_context.reset(token)

    @app.exception_handler(AgentServiceError)
    async def agent_service_error_handler(
        _request: Request, error: AgentServiceError
    ) -> JSONResponse:
        LOGGER.error(
            "agent_dependency_failed",
            extra={"error_type": type(error).__name__},
        )
        return JSONResponse(
            status_code=503,
            content={
                "detail": "The agent is temporarily unavailable",
                "request_id": request_id_context.get(),
            },
        )

    return app


app = create_app()
