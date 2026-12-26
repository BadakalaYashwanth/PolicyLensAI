# Step 11 — MCP Client Setup

## Start the server

```bash
cd backend
# shares DATABASE_URL + JWT_SECRET with the REST API by default config
MCP_PORT=8001 python -m mcp_server.server
# → Streamable HTTP endpoint: http://127.0.0.1:8001/mcp  (/health open)
```

Local stdio (desktop clients):

```bash
MCP_TRANSPORT=stdio MCP_LOCAL_USER_ID=<your-user-uuid> python -m mcp_server.server
```

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `MCP_HOST` | `0.0.0.0` | Bind address (HTTP mode) |
| `MCP_PORT` | `8001` | Port (HTTP mode) |
| `MCP_TRANSPORT` | `streamable-http` | `streamable-http` or `stdio` |
| `MCP_HTTP_PATH` | `/mcp` | Streamable HTTP endpoint path |
| `MCP_STATELESS_HTTP` | `true` | Stateless sessions (no sticky state) |
| `MCP_RATE_LIMIT_PER_MINUTE` | `120` | Per-user request budget |
| `MCP_MAX_BODY_BYTES` | `1048576` | Request-size cap |
| `MCP_LOG_LEVEL` | `INFO` | Logging level |
| `MCP_LOCAL_USER_ID` | _(unset)_ | stdio-only identity |

App-level values (`DATABASE_URL`, `JWT_SECRET`, `STORAGE_ROOT`) come
from the existing application configuration — see
`step-11-authentication.md`.

## Connect with the official Python SDK

```python
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

async with streamablehttp_client(
    "http://127.0.0.1:8001/mcp",
    headers={"Authorization": f"Bearer {token}"},  # PolicyLens JWT
) as (read, write, _):
    async with ClientSession(read, write) as session:
        await session.initialize()
        tools = await session.list_tools()
        result = await session.call_tool(
            "get_policy_summary", {"document_id": "<document-uuid>"}
        )
        print(result.structured_content)  # standard envelope
```

A complete worked example with a real analysis lifecycle is in
`screenshots/run_step11_mcp_client.py`; its captured output is
`screenshots/step11-mcp-client-log.txt` (screenshot:
`screenshots/44-mcp-client-calls.png`).

## Connect with MCP Inspector (official)

```bash
npx -y @modelcontextprotocol/inspector
# UI: http://127.0.0.1:6274 (proxy token printed at startup)
```

In the Inspector: Transport Type = **Streamable HTTP**, URL =
`http://127.0.0.1:8001/mcp`, and add header
`Authorization: Bearer <PolicyLens JWT>` in the authentication/headers
section, then Connect → Tools → select a tool → Run.

## Generic client configuration (JSON)

```json
{
  "mcpServers": {
    "policylens": {
      "url": "http://127.0.0.1:8001/mcp",
      "headers": { "Authorization": "Bearer <PolicyLens JWT>" }
    }
  }
}
```
