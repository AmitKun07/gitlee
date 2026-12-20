import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.health import router as root_health_router
from app.api.v1.router import api_v1_router
from app.cache.redis import redis_manager
from app.core.config import get_settings
from app.core.correlation import (
    get_request_id,
    normalize_request_id,
    reset_operation,
    reset_request_id,
    set_operation,
    set_request_id,
)
from app.core.error_tracking import report_exception
from app.core.logging import configure_logging
from app.core.metrics import metrics_registry
from app.db.session import close_database

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and graceful shutdown resources."""
    settings = get_settings()
    configure_logging(
        settings.log_level,
        service="gitlee-api",
        environment=settings.environment,
        log_format=settings.log_format,
    )
    logger.info("Starting %s (%s)", settings.app_name, settings.environment)
    yield
    logger.info("Shutting down %s", settings.app_name)
    await redis_manager.close()
    await close_database()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def observability_and_security_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        incoming_id = request.headers.get("x-request-id") or request.headers.get("x-correlation-id")
        request_id = normalize_request_id(incoming_id)
        req_token = set_request_id(request_id)
        op_token = set_operation("http.request")
        started = time.perf_counter()
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        try:
            response = await call_next(request)
            status_code = response.status_code
        finally:
            duration_ms = (time.perf_counter() - started) * 1000.0
            route_obj = request.scope.get("route")
            route_label = getattr(route_obj, "path", request.url.path)
            if settings.gitlee_metrics_enabled and route_label != "/metrics":
                metrics_registry.record_http_request(
                    method=request.method,
                    route=route_label,
                    status_code=status_code,
                    duration_ms=duration_ms,
                )
            logger.info(
                "%s %s -> %d (%.1fms)",
                request.method,
                route_label,
                status_code,
                duration_ms,
                extra={
                    "duration_ms": round(duration_ms, 2),
                    "status_code": status_code,
                    "outcome": "ok" if status_code < 400 else "error",
                },
            )
            reset_operation(op_token)
            reset_request_id(req_token)

        response.headers.setdefault("X-Request-ID", request_id)
        response.headers.setdefault("X-Correlation-ID", request_id)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        if settings.environment == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        req_id = get_request_id()
        report_exception(
            exc=exc,
            operation="http.unhandled_exception",
            request_id=req_id,
            settings=settings,
            context={"method": request.method, "path": request.url.path},
        )
        logger.error(
            "Unhandled API exception on %s %s: %s",
            request.method,
            request.url.path,
            type(exc).__name__,
            extra={"outcome": "error", "error_category": type(exc).__name__},
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error", "request_id": req_id},
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Accept",
            "Content-Type",
            "X-Correlation-ID",
            "X-Gitlee-Session",
            "X-Request-ID",
        ],
        expose_headers=["X-Request-ID", "X-Correlation-ID", "Retry-After"],
    )

    app.include_router(root_health_router)
    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
