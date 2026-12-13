"""System status and the real-time WebSocket stream."""

import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from redis.asyncio import Redis

from app.api.deps import DB, AppSettings, CurrentUser
from app.config import get_settings
from app.core.security import COOKIE_NAME, decode_access_token
from app.services.events import EVENTS_CHANNEL
from app.services.queue import get_queue
from app.services.status_service import system_status

logger = logging.getLogger(__name__)
router = APIRouter(tags=["system"])


@router.get("/status")
async def status(db: DB, settings: AppSettings, _: CurrentUser) -> dict:
    result = await system_status(db, settings)
    try:
        result["system"]["queued"] = await get_queue().queued_count()
    except Exception:
        result["system"]["queued"] = None
    return result


@router.websocket("/ws")
async def events(websocket: WebSocket) -> None:
    token = websocket.cookies.get(COOKIE_NAME) or websocket.query_params.get("token")
    if not token or not decode_access_token(token):
        await websocket.close(code=4401)
        return
    await websocket.accept()
    client = Redis.from_url(get_settings().redis_url, decode_responses=True)
    pubsub = client.pubsub()
    await pubsub.subscribe(EVENTS_CHANNEL)

    async def forward() -> None:
        async for message in pubsub.listen():
            if message.get("type") == "message":
                await websocket.send_text(message["data"])

    async def receive() -> None:
        while True:
            await websocket.receive_text()

    tasks = [asyncio.create_task(forward()), asyncio.create_task(receive())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    except WebSocketDisconnect:
        pass
    finally:
        for task in tasks:
            task.cancel()
        await pubsub.unsubscribe(EVENTS_CHANNEL)
        await pubsub.aclose()
        await client.aclose()
