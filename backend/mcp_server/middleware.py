"""HTTP security middleware for the MCP server (Step 11 §4, §12).

Pure ASGI middleware (no task-hopping, so the auth contextvar flows
into tool handlers): Bearer-JWT authentication, per-user rate
limiting, request-size limits, and an unauthenticated `/health`.
Rejected requests return the standard error envelope as JSON and
never include internal details. Tokens are never logged.
"""

import json
import logging
import time
from collections import defaultdict

from mcp_server.auth import authenticate_bearer_token, reset_auth_context, set_auth_context
from mcp_server.config import McpSettings

logger = logging.getLogger("policylens.mcp.http")


def _json_response(status: int, payload: dict):
    body = json.dumps(payload).encode()
    return status, body


class _RateLimiter:
    """Sliding-window limiter keyed by user id (in-process; single-instance)."""

    def __init__(self, per_minute: int):
        self.per_minute = max(per_minute, 1)
        self._hits: dict[str, list[float]] = defaultdict(list)

    def allow(self, user_id: str) -> bool:
        now = time.monotonic()
        window = [t for t in self._hits[user_id] if now - t < 60.0]
        if len(window) >= self.per_minute:
            self._hits[user_id] = window
            return False
        window.append(now)
        self._hits[user_id] = window
        return True


class McpSecurityMiddleware:
    def __init__(self, app, settings: McpSettings):
        self.app = app
        self.settings = settings
        self.limiter = _RateLimiter(settings.rate_limit_per_minute)

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "GET")

        if path == "/health" and method == "GET":
            status, body = _json_response(200, {"status": "ok", "service": "policylens-mcp"})
            await send({"type": "http.response.start", "status": status,
                        "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": body})
            return

        # Request-size limit (declared length; SDK enforces actual bytes too).
        headers = {k.decode(): v.decode() for k, v in scope.get("headers", [])}
        content_length = headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > self.settings.max_body_bytes:
                    await self._reject(send, 413, "request_too_large",
                                       "The request body exceeds the MCP size limit.")
                    return
            except ValueError:
                pass

        auth_header = headers.get("authorization", "")
        token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
        if not token:
            logger.info("mcp_http_rejected reason=missing_token path=%s", path)
            await self._reject(send, 401, "authentication_required",
                               "A Bearer token is required for MCP access.")
            return

        user_id = await authenticate_bearer_token(token)
        if user_id is None:
            logger.info("mcp_http_rejected reason=invalid_token path=%s", path)
            await self._reject(send, 401, "authentication_required",
                               "The presented token is invalid or expired.")
            return

        if not self.limiter.allow(user_id):
            logger.info("mcp_http_rejected reason=rate_limited user=%s path=%s", user_id, path)
            await self._reject(send, 429, "rate_limited",
                               "Too many MCP requests. Slow down and retry shortly.")
            return

        token_ctx = set_auth_context(user_id)
        try:
            await self.app(scope, receive, send)
        finally:
            reset_auth_context(token_ctx)

    @staticmethod
    async def _reject(send, status: int, code: str, message: str) -> None:
        _, body = _json_response(status, {
            "success": False, "error_code": code, "message": message,
            "retryable": status in (429, 413),
        })
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": body})
