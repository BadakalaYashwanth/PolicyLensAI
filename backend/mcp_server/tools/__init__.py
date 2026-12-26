"""MCP tool modules (Step 11 §5–§7).

Each module exposes plain async core coroutines
``handler(user_id=…, **args) -> envelope dict`` plus a
``register(mcp)`` that binds them as MCP tools. Cores are shared with
the LangGraph adapter so authorization lives in exactly one place.
"""
