"""FastAPI dependencies: DB session, settings, storage and the authenticated user."""

import uuid
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.core.errors import AuthError
from app.core.security import COOKIE_NAME, decode_access_token
from app.database import get_db
from app.models.user import User
from app.services.storage import StorageBackend, get_storage


def token_from_request(request: Request) -> str | None:
    token = request.cookies.get(COOKIE_NAME)
    if token:
        return token
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return None


async def current_user(request: Request, db: Annotated[AsyncSession, Depends(get_db)]) -> User:
    token = token_from_request(request)
    user_id = decode_access_token(token) if token else None
    if not user_id:
        raise AuthError()
    user = await db.get(User, uuid.UUID(user_id))
    if user is None or not user.is_active:
        raise AuthError()
    return user


DB = Annotated[AsyncSession, Depends(get_db)]
CurrentUser = Annotated[User, Depends(current_user)]
AppSettings = Annotated[Settings, Depends(get_settings)]
Storage = Annotated[StorageBackend, Depends(get_storage)]
