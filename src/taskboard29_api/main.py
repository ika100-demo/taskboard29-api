"""FastAPI entry point for taskboard29-api."""

from __future__ import annotations

import os

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from . import __version__, db
from .logging_config import configure_logging
from .metrics import MetricsMiddleware
from .tasks import TaskStore
from .tasks import router as tasks_router
from .tracing import configure_tracing, tracing_enabled

configure_logging(level=os.environ.get("LOG_LEVEL", "INFO"))
if tracing_enabled():
    configure_tracing()

logger = structlog.get_logger()


class HealthResponse(BaseModel):
    status: str


async def _task_store_unavailable(request: Request, exc: Exception) -> JSONResponse:
    logger.warning("task_store_unavailable", error=type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "The task store is unavailable."})


def create_app() -> FastAPI:
    """Build an independent application instance with its own task store."""
    app = FastAPI(title="taskboard29-api", version=__version__)
    app.add_middleware(MetricsMiddleware)
    if tracing_enabled():
        FastAPIInstrumentor.instrument_app(app)
    app.include_router(tasks_router)
    app.state.task_store = TaskStore()
    app.add_exception_handler(db.TaskStoreUnavailable, _task_store_unavailable)

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        """Liveness probe — returns 200 as long as the process is responding."""
        return HealthResponse(status="ok")

    @app.get("/ready", response_model=HealthResponse)
    def ready() -> HealthResponse | JSONResponse:
        """Readiness probe — 200 when the database answers, else 503."""
        if db.ping():
            return HealthResponse(status="ready")
        return JSONResponse(status_code=503, content={"status": "not ready"})

    @app.get("/ping")
    def ping() -> dict[str, str]:
        """Simple ping endpoint."""
        return {"pong": "taskboard29-api"}

    @app.get("/metrics")
    def metrics() -> Response:
        """Prometheus scrape endpoint."""
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
