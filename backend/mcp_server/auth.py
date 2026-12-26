"""MCP authentication context (Step 11 §4).

Identity is established **only** by validating the caller's Bearer
JWT (the same tokens the REST API issues) in the HTTP middleware.
The validated user id is stored in a context variable for the
duration of the request; tools read it via :func:`require_user_id`.
Tool arguments never carry identity — there is intentionally no
``user_id`` parameter on any tool.

For the in-process LangGraph adapter and tests, the context can be
set programmatically (`set_auth_context`) by trusted server-side
code only.
"""

import contextvars
import logging
from dataclasses import dataclass

from app.core.security import decode_access_token
from app.database.models.user import User
from app.database.session import async_session

from mcp_server.errors import McpToolError

logger = logging.getLogger("policylens.mcp.auth")


@dataclass(frozen=True)
class AuthContext:
    user_id: str


_auth_context: contextvars.ContextVar[AuthContext | None] = contextvars.ContextVar(
    "policylens_mcp_auth", default=None
)


def set_auth_context(user_id: str) -> contextvars.Token:
    return _auth_context.set(AuthContext(user_id=user_id))


def reset_auth_context(token: contextvars.Token) -> None:
    _auth_context.reset(token)


def get_auth_context() -> AuthContext | None:
    return _auth_context.get()


def require_user_id() -> str:
    ctx = _auth_context.get()
    if ctx is None or not ctx.user_id:
        raise McpToolError(
            "authentication_required",
            "No authenticated user context. Present a valid Bearer token "
            "(or, for local stdio use, configure a local user).",
        )
    return ctx.user_id


async def authenticate_bearer_token(token: str) -> str | None:
    """Validate a Bearer token exactly like the REST API does.

    Returns the user id when the JWT is valid *and* the user exists;
    otherwise None. The token itself is never logged.
    """
    user_id = decode_access_token(token)
    if user_id is None:
        return None
    async with async_session() as db:
        user = await db.get(User, user_id)
        return user.id if user is not None else None
