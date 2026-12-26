"""MCP server configuration (Step 11 §3).

MCP-specific values come from `MCP_*` environment variables.
Application values (JWT secret, database URL, storage root) are
**reused** from `app.core.config.get_settings()` — never duplicated.
"""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class McpSettings:
    host: str = "0.0.0.0"
    port: int = 8001
    # "streamable-http" (default, deployed) or "stdio" (local dev only)
    transport: str = "streamable-http"
    streamable_http_path: str = "/mcp"
    stateless_http: bool = True
    # Per-user request budget enforced by the HTTP middleware.
    rate_limit_per_minute: int = 120
    # Hard request-body cap (middleware + SDK layers).
    max_body_bytes: int = 1_048_576
    log_level: str = "INFO"
    # stdio local-dev only: when set, tools run as this user id.
    # Never set in deployed (HTTP) mode. See step-11-authentication.md.
    local_user_id: str = ""


def get_mcp_settings() -> McpSettings:
    return McpSettings(
        host=os.environ.get("MCP_HOST", "0.0.0.0"),
        port=int(os.environ.get("MCP_PORT", "8001")),
        transport=os.environ.get("MCP_TRANSPORT", "streamable-http").strip().lower(),
        streamable_http_path=os.environ.get("MCP_HTTP_PATH", "/mcp"),
        stateless_http=os.environ.get("MCP_STATELESS_HTTP", "true").lower() != "false",
        rate_limit_per_minute=int(os.environ.get("MCP_RATE_LIMIT_PER_MINUTE", "120")),
        max_body_bytes=int(os.environ.get("MCP_MAX_BODY_BYTES", str(1_048_576))),
        log_level=os.environ.get("MCP_LOG_LEVEL", "INFO").upper(),
        local_user_id=os.environ.get("MCP_LOCAL_USER_ID", "").strip(),
    )
