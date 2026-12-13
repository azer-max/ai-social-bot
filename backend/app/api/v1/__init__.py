from fastapi import APIRouter

from app.api.v1 import ai, auth, jobs, logs, media, music, public, settings, social, system, telegram

api_router = APIRouter(prefix="/api/v1")
for module in (auth, jobs, media, ai, music, social, telegram, logs, settings, system, public):
    api_router.include_router(module.router)

__all__ = ["api_router"]
