"""PolicyLens MCP server entrypoint (Step 11 §2–§3).

Run (Streamable HTTP, default):

    MCP_PORT=8001 python -m mcp_server.server

Run (stdio, local development only):

    MCP_TRANSPORT=stdio MCP_LOCAL_USER_ID=<user-uuid> python -m mcp_server.server

The server holds no business logic: tools delegate to the existing
application services. Configuration for the app (JWT, database) is
the shared `app.core.config` — this module only adds `MCP_*` knobs.
"""

import logging

from mcp.server.mcpserver import MCPServer

from mcp_server.config import McpSettings, get_mcp_settings
from mcp_server.middleware import McpSecurityMiddleware
from mcp_server.tools import analysis_tools, delivery_tools, policy_tools, report_tools

INSTRUCTIONS = (
    "PolicyLens AI exposes policy documents, saved analysis findings, "
    "supporting evidence and generated PDF reports owned by the "
    "authenticated user. All data comes from the user's own uploaded "
    "policy documents. Delivery tools are contracts only in this step "
    "and never send anything."
)


def create_mcp_server(settings: McpSettings | None = None) -> MCPServer:
    settings = settings or get_mcp_settings()
    # mcp 2.x: transport settings moved from the constructor to
    # streamable_http_app() (see create_app below).
    mcp = MCPServer(
        "PolicyLens AI",
        instructions=INSTRUCTIONS,
        log_level=settings.log_level,
    )
    policy_tools.register(mcp)
    analysis_tools.register(mcp)
    report_tools.register(mcp)
    delivery_tools.register(mcp)
    return mcp


def create_app(settings: McpSettings | None = None):
    """ASGI app: MCP streamable-HTTP app behind the security middleware."""
    settings = settings or get_mcp_settings()
    mcp = create_mcp_server(settings)
    inner = mcp.streamable_http_app(
        streamable_http_path=settings.streamable_http_path,
        stateless_http=settings.stateless_http,
        max_request_body_size=settings.max_body_bytes,
        host=settings.host,
    )
    return McpSecurityMiddleware(inner, settings)


def main() -> None:
    settings = get_mcp_settings()
    logging.basicConfig(level=settings.log_level)
    mcp = create_mcp_server(settings)

    if settings.transport == "stdio":
        # Local-dev boundary: identity comes from server configuration,
        # never from a client argument. Unset => tools refuse to run.
        if settings.local_user_id:
            from mcp_server.auth import set_auth_context

            set_auth_context(settings.local_user_id)
        mcp.run(transport="stdio")
        return

    if settings.transport != "streamable-http":
        raise SystemExit(f"Unsupported MCP_TRANSPORT: {settings.transport!r} "
                         "(use 'streamable-http' or 'stdio').")

    import uvicorn

    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
