from fastapi import APIRouter, Response
from sqlalchemy import select

from app.api.deps import DB, AppSettings, CurrentUser
from app.core.errors import AppError, AuthError
from app.core.security import COOKIE_NAME, create_access_token, hash_password, verify_password
from app.models.base import utcnow
from app.models.enums import LogLevel
from app.models.user import User
from app.schemas.auth import ChangePasswordRequest, LoginRequest, UserOut
from app.schemas.common import Message
from app.services.logging import log_event

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=UserOut)
async def login(body: LoginRequest, response: Response, db: DB, settings: AppSettings) -> User:
    user = (await db.execute(select(User).where(User.email == body.email.lower()))).scalar_one_or_none()
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        await log_event(service="Auth", event="auth.login_failed", message=f"Failed login for {body.email}", level=LogLevel.WARNING)
        raise AuthError("Invalid email or password")
    user.last_login_at = utcnow()
    response.set_cookie(
        COOKIE_NAME,
        create_access_token(str(user.id)),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.access_token_expire_hours * 3600,
        path="/",
    )
    await log_event(service="Auth", event="auth.login", message=f"{user.email} signed in")
    return user


@router.post("/logout", response_model=Message)
async def logout(response: Response) -> Message:
    response.delete_cookie(COOKIE_NAME, path="/")
    return Message(message="Signed out")


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser) -> User:
    return user


@router.post("/change-password", response_model=Message)
async def change_password(body: ChangePasswordRequest, user: CurrentUser, db: DB) -> Message:
    if not verify_password(body.current_password, user.password_hash):
        raise AppError("Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    await db.flush()
    await log_event(service="Auth", event="auth.password_changed", message=f"{user.email} changed password")
    return Message(message="Password updated")
