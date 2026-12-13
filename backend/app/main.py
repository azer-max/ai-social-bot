"""FastAPI application: API, startup seeding and the Telegram bot lifecycle."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from app.api.v1 import api_router
from app.config import get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging
from app.core.security import hash_password
from app.database import SessionLocal, engine
from app.models.enums import LogLevel
from app.models.user import User
from app.services.ai.prompt_service import seed_default_prompts
from app.services.logging import log_event
from app.services.music.music_service import scan_library
from app.services.queue import get_queue

logger = logging.getLogger(__name__)


async def seed(settings) -> None:
    async with SessionLocal() as session:
        users = (await session.execute(select(func.count(User.id)))).scalar_one()
        if users == 0:
            session.add(
                User(email=settings.admin_email.lower(), name="Admin", password_hash=hash_password(settings.admin_password), is_admin=True)
            )
            logger.info("Created admin user %s", settings.admin_email)
        created = await seed_default_prompts(session)
        added = await scan_library(session, settings)
        await session.commit()
    if created or added:
        logger.info("Seeded %s prompt(s), registered %s music track(s)", created, added)


async def start_telegram(app: FastAPI, settings) -> None:
    app.state.telegram_bot = None
    if not (settings.telegram_configured() and settings.run_telegram_bot):
        return
    from app.services.telegram.bot import TelegramBotService

    try:
        bot = TelegramBotService(settings)
        await bot.start()
        app.state.telegram_bot = bot
    except Exception as exc:
        logger.exception("Telegram bot failed to start")
        await log_event(service="TelegramBot", event="telegram.start_failed", message=f"Telegram bot failed to start: {exc}", level=LogLevel.ERROR)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.secret_key.startswith("change-this"):
        logger.warning("SECRET_KEY is the default value. Set a long random SECRET_KEY in backend/.env")
    if settings.mock_external_apis:
        logger.warning("MOCK_EXTERNAL_APIS=true: Gemini, TikTok and Facebook calls are simulated")
    try:
        await seed(settings)
    except Exception:
        logger.exception("Startup seeding failed. Did you run `alembic upgrade head`?")
    await start_telegram(app, settings)
    yield
    bot = getattr(app.state, "telegram_bot", None)
    if bot is not None:
        await bot.stop()
    await get_queue().close()
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan, docs_url="/docs", redoc_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status, content={"detail": exc.message, "code": exc.code})

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", []) if p != "body")
        return JSONResponse(status_code=422, content={"detail": f"{where}: {first.get('msg', 'Invalid request')}", "code": "validation_error"})

    @app.get("/health", tags=["system"])
    async def health() -> dict:
        return {"ok": True, "app": settings.app_name, "mock_mode": settings.mock_external_apis}

    @app.get("/", tags=["system"])
    async def root() -> dict:
        return {"app": settings.app_name, "api": "/api/v1", "docs": "/docs", "dashboard": settings.dashboard_public_url}

    app.include_router(api_router)
    return app


app = create_app()
