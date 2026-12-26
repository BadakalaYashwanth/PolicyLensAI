"""Structured tool-response envelope and error mapping (Step 11 §8).

Every tool returns the same predictable envelope:

- success: ``{"success": True, "tool_name": …, "data": …, "message": …}``
- error:   ``{"success": False, "tool_name": …, "error_code": …,
             "message": …, "retryable": …}``

Internal details (stack traces, SQL, paths, tokens) never appear in
messages; details are logged server-side with ids only.
"""

import logging

from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import ApiError

logger = logging.getLogger("policylens.mcp.tools")


class McpToolError(Exception):
    """Deliberate, client-safe tool failure."""

    def __init__(self, code: str, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


def success(tool_name: str, data: dict, message: str) -> dict:
    return {"success": True, "tool_name": tool_name, "data": data, "message": message}


def failure(tool_name: str, code: str, message: str, *, retryable: bool = False) -> dict:
    return {
        "success": False,
        "tool_name": tool_name,
        "error_code": code,
        "message": message,
        "retryable": retryable,
    }


def map_exception(tool_name: str, exc: BaseException) -> dict:
    """Translate known exception families into the error envelope."""
    if isinstance(exc, McpToolError):
        return failure(tool_name, exc.code, exc.message, retryable=exc.retryable)
    if isinstance(exc, ApiError):
        if exc.status_code == 404:
            return failure(tool_name, "resource_not_found", exc.message)
        if exc.status_code == 409:
            retryable = exc.code in ("analysis_not_ready", "no_analysis")
            return failure(tool_name, exc.code, exc.message, retryable=retryable)
        if exc.status_code == 401:
            return failure(tool_name, "authentication_required", exc.message)
        if exc.status_code == 422:
            return failure(tool_name, exc.code or "invalid_argument", exc.message)
        # Pass through deliberate application codes (e.g. Step 12 provider
        # errors); 5xx classes are retryable by default.
        return failure(
            tool_name, exc.code or "request_rejected", exc.message,
            retryable=exc.status_code >= 500,
        )
    if isinstance(exc, SQLAlchemyError):
        logger.warning("mcp_database_error tool=%s", tool_name, exc_info=True)
        return failure(
            tool_name, "database_unavailable",
            "The database is temporarily unavailable. Please retry.", retryable=True,
        )
    logger.exception("mcp_tool_unexpected_error tool=%s", tool_name)
    return failure(tool_name, "internal_error", "The tool call failed internally.")


def invalid_argument(message: str) -> McpToolError:
    return McpToolError("invalid_argument", message)
