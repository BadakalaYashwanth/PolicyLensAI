"""PolicyLens AI API — Step 3 backend workflow & database integration.

Run:  uvicorn app.main:app --host 0.0.0.0 --port 8000
"""

import logging
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from app.api.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging

# --- Minimal in-memory rate limiter for auth endpoints -----------------------
# Protects register/login from credential-stuffing bursts in development.
# A production deployment should enforce limits at the gateway/reverse proxy.
_AUTH_LIMIT = 30  # requests per window per IP
_AUTH_WINDOW_SECONDS = 60
_auth_hits: dict[str, deque] = defaultdict(deque)


async def auth_rate_limit_middleware(request: Request, call_next):
    if request.url.path.startswith("/api/v1/auth/") and request.method == "POST":
        now = time.monotonic()
        hits = _auth_hits[request.client.host if request.client else "unknown"]
        while hits and hits[0] < now - _AUTH_WINDOW_SECONDS:
            hits.popleft()
        if len(hits) >= get_settings().auth_rate_limit:
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "Too many authentication attempts. Please wait and retry.",
                    "code": "rate_limited",
                },
            )
        hits.append(now)
    return await call_next(request)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    logger = logging.getLogger("policylens.main")
    if settings.jwt_secret == "dev-only-change-me":
        logger.warning(
            "JWT_SECRET is the development default. Set a strong JWT_SECRET "
            "before any non-local deployment (API and MCP must share it)."
        )
    _docs_kwargs = (
        {"docs_url": None, "redoc_url": None, "openapi_url": None}
        if settings.is_production
        else {}
    )
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="PolicyLens AI backend — documents, analyses, jobs, reports foundation.",
        **_docs_kwargs,
    )
    register_exception_handlers(app)
    app.middleware("http")(auth_rate_limit_middleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )
    app.include_router(api_router)

    @app.get("/")
    async def root() -> dict:
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/api/v1/health",
        }

    return app


app = create_app()
