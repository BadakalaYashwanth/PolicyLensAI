"""Shared tool dependencies (Step 11 §3).

Provides the standard call wrapper (auth resolution, audit logging,
exception → envelope mapping) and owner-scoped loaders built on the
existing application services. No business logic is duplicated here:
document/analysis/report access goes through `app.services.*`.
"""

import functools
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any, TypeVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.analysis import Analysis
from app.database.models.document import Document
from app.database.session import async_session
from app.services import analysis_service, document_service

from mcp_server.auth import require_user_id
from mcp_server.errors import McpToolError, invalid_argument, map_exception

logger = logging.getLogger("policylens.mcp.audit")


@asynccontextmanager
async def db_session() -> AsyncSession:
    """Shared session factory from the application (never duplicated)."""
    async with async_session() as db:
        yield db


def validate_id(value: str, field: str) -> str:
    """Require a non-empty UUID-shaped id argument."""
    cleaned = (value or "").strip()
    try:
        return str(uuid.UUID(cleaned))
    except (ValueError, AttributeError, TypeError):
        raise invalid_argument(f"{field} must be a valid id.")


async def load_owned_document(db: AsyncSession, *, user_id: str, document_id: str) -> Document:
    """Existing ownership-checked loader (404-style for foreign ids)."""
    return await document_service.get_owned_document(
        db, document_id=document_id, owner_id=user_id
    )


async def load_latest_analysis(
    db: AsyncSession, *, document: Document, user_id: str
) -> Analysis | None:
    return await analysis_service.get_latest_analysis(
        db, document_id=document.id, owner_id=user_id
    )


async def load_report_snapshot(
    db: AsyncSession, *, document: Document, analysis: Analysis
):
    """Read-only snapshot via the Step 10 data layer (no re-analysis).

    `prepare_report_data` only needs a Report's id/type/version for
    labelling; a transient instance is used here purely as a carrier
    (it is never persisted).
    """
    from datetime import datetime, timezone

    from app.database.models.report import Report
    from app.services.reporting.data import prepare_report_data

    transient = Report(
        id="mcp-read",
        document_id=document.id,
        analysis_id=analysis.id,
        owner_id=analysis.owner_id,
        status="ready",
        language="en",
        report_type="full",
        version=1,
    )
    return await prepare_report_data(
        db,
        report=transient,
        document=document,
        analysis=analysis,
        generated_at=datetime.now(timezone.utc),
    )


def require_analysis(analysis: Analysis | None) -> Analysis:
    if analysis is None:
        raise McpToolError(
            "analysis_not_found",
            "No analysis exists for this document yet. Run the analysis in "
            "PolicyLens first, then retry.",
            retryable=True,
        )
    return analysis


_F = TypeVar("_F", bound=Callable[..., Awaitable[dict]])


def enveloped(tool_name: str) -> Callable[[_F], _F]:
    """Decorator: core handlers always return the envelope dict.

    Deliberate errors (McpToolError), application ApiErrors and
    SQLAlchemy failures are mapped by `map_exception`; nothing
    internal leaks. `call_tool` remains the outer safety net.
    """

    def decorator(fn: _F) -> _F:
        @functools.wraps(fn)
        async def wrapper(*args, **kwargs) -> dict:
            try:
                return await fn(*args, **kwargs)
            except Exception as exc:
                return map_exception(tool_name, exc)

        return wrapper  # type: ignore[return-value]

    return decorator


async def call_tool(
    tool_name: str,
    handler: Callable[..., Awaitable[dict]],
    **kwargs: Any,
) -> dict:
    """Execute a core tool coroutine under auth + audit + envelope rules.

    The authenticated user id comes from the auth context (validated
    Bearer token / trusted in-process context), never from arguments.
    """
    started = time.monotonic()
    user_id: str | None = None
    try:
        user_id = require_user_id()
        result = await handler(user_id=user_id, **kwargs)
    except Exception as exc:  # envelope everything; never leak internals
        envelope = map_exception(tool_name, exc)
        logger.info(
            "mcp_tool_call tool=%s user=%s outcome=%s latency_ms=%d",
            tool_name, user_id or "-", envelope.get("error_code", "error"),
            int((time.monotonic() - started) * 1000),
        )
        return envelope
    logger.info(
        "mcp_tool_call tool=%s user=%s outcome=ok latency_ms=%d",
        tool_name, user_id or "-", int((time.monotonic() - started) * 1000),
    )
    return result
