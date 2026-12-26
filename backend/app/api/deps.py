"""Shared FastAPI dependencies: database session + current user."""

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import unauthorized
from app.core.security import decode_access_token
from app.database.models.user import User
from app.database.session import get_db

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None:
        raise unauthorized("Authentication required.")
    user_id = decode_access_token(credentials.credentials)
    if user_id is None:
        raise unauthorized("Invalid or expired token.")
    user = await db.get(User, user_id)
    if user is None:
        raise unauthorized("Invalid or expired token.")
    return user
