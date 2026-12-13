"""Analyse the whole music library (listening notes for smart music selection).

ARQ task `analyze_music_library`, or one-off from backend/: `.venv/bin/python -m app.workers.music [--missing]`.
"""

import asyncio
import sys

from sqlalchemy import select

from app.config import Settings, get_settings
from app.database import SessionLocal
from app.models.enums import LogLevel
from app.models.music import MusicTrack
from app.services.logging import log_event
from app.services.music.music_service import describe_track, ensure_analyzed, scan_library


async def analyze_library(settings: Settings, *, force: bool = True) -> list[MusicTrack]:
    async with SessionLocal() as session:
        await scan_library(session, settings)
        tracks = list((await session.execute(select(MusicTrack).order_by(MusicTrack.mood, MusicTrack.title))).scalars())
        await ensure_analyzed(session, settings, tracks, force=force)
        await session.commit()
        failed = [t for t in tracks if t.analysis_error]
        await log_event(
            service="MusicService",
            event="music.library_analyzed",
            message=f"Analysed {len(tracks) - len(failed)} of {len(tracks)} track(s)" + (f"; failed: {', '.join(t.title for t in failed)}" if failed else ""),
            level=LogLevel.WARNING if failed else LogLevel.SUCCESS,
        )
        return tracks


async def analyze_music_library(ctx: dict, force: bool = True) -> int:
    return len(await analyze_library(ctx["settings"], force=force))


async def _main(force: bool) -> None:
    tracks = await analyze_library(get_settings(), force=force)
    for track in tracks:
        notes = track.analysis or {}
        status = describe_track(track) or f"FAILED: {track.analysis_error}"
        print(f"{track.title[:60]:60}  {notes.get('duration', '-'):>6}s  start {notes.get('start_offset', '-'):>5}s  {status}")


if __name__ == "__main__":
    asyncio.run(_main(force="--missing" not in sys.argv))
