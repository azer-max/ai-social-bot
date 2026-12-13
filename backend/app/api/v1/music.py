import uuid

from fastapi import APIRouter, File, Form, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.api.deps import DB, AppSettings, CurrentUser
from app.core.errors import AppError, NotFoundError
from app.models.enums import LogLevel
from app.models.music import MUSIC_MOODS, MusicTrack
from app.schemas.common import Message
from app.schemas.music import TrackOut, TrackUpdate
from app.services.logging import log_event
from app.services.music.music_service import (
    active_tracks,
    analyze_and_store,
    describe_track,
    ensure_analyzed,
    save_upload,
    scan_library,
    track_path,
)

router = APIRouter(prefix="/music", tags=["music"])
MAX_AUDIO_BYTES = 40 * 1024 * 1024


@router.get("/moods")
async def moods(_: CurrentUser) -> list[str]:
    return MUSIC_MOODS


@router.get("", response_model=list[TrackOut])
async def list_tracks(db: DB, _: CurrentUser, mood: str | None = None, active: bool | None = None) -> list[MusicTrack]:
    query = select(MusicTrack).order_by(MusicTrack.mood, MusicTrack.title)
    if mood:
        query = query.where(MusicTrack.mood == mood)
    if active is not None:
        query = query.where(MusicTrack.active.is_(active))
    return list((await db.execute(query)).scalars())


@router.post("", response_model=TrackOut, status_code=status.HTTP_201_CREATED)
async def upload_track(
    db: DB,
    settings: AppSettings,
    _: CurrentUser,
    file: UploadFile = File(...),
    title: str | None = Form(None),
    artist: str | None = Form(None),
    mood: str = Form("Trending"),
    genre: str | None = Form(None),
    language: str | None = Form(None),
    tags: str = Form(""),
) -> MusicTrack:
    data = await file.read()
    if len(data) > MAX_AUDIO_BYTES:
        raise AppError("Audio file is larger than 40MB")
    track = await save_upload(
        db, settings, filename=file.filename or "track.mp3", data=data, title=title, artist=artist, mood=mood,
        genre=genre, language=language, tags=[t.strip() for t in tags.split(",") if t.strip()],
    )
    await log_event(service="MusicService", event="music.uploaded", message=f"Track '{track.title}' uploaded ({track.mood})", level=LogLevel.SUCCESS)
    return track


@router.post("/scan", response_model=Message)
async def scan(db: DB, settings: AppSettings, _: CurrentUser) -> Message:
    added = await scan_library(db, settings)
    analysed = await ensure_analyzed(db, settings, await active_tracks(db))
    await log_event(service="MusicService", event="music.scanned", message=f"Library scan added {added} track(s), analysed {analysed}")
    return Message(message=f"Added {added} track(s) from assets/audio, analysed {analysed}")


@router.post("/analyze", response_model=Message)
async def analyze_all(db: DB, settings: AppSettings, _: CurrentUser) -> Message:
    tracks = list((await db.execute(select(MusicTrack))).scalars())
    await ensure_analyzed(db, settings, tracks, force=True)
    failed = sum(1 for t in tracks if t.analysis_error)
    await log_event(service="MusicService", event="music.analyzed", message=f"Analysed {len(tracks)} track(s), {failed} failed")
    return Message(message=f"Analysed {len(tracks) - failed} of {len(tracks)} track(s)")


@router.post("/{track_id}/analyze", response_model=TrackOut)
async def analyze_one(track_id: uuid.UUID, db: DB, settings: AppSettings, _: CurrentUser) -> MusicTrack:
    track = await db.get(MusicTrack, track_id)
    if track is None:
        raise NotFoundError("Track not found")
    await analyze_and_store(db, settings, track)
    if track.analysis_error:
        raise AppError(f"Could not analyse '{track.title}': {track.analysis_error}")
    await log_event(service="MusicService", event="music.analyzed", message=f"Track '{track.title}' re-analysed: {describe_track(track)}")
    return track


@router.put("/{track_id}", response_model=TrackOut)
async def update_track(track_id: uuid.UUID, body: TrackUpdate, db: DB, _: CurrentUser) -> MusicTrack:
    track = await db.get(MusicTrack, track_id)
    if track is None:
        raise NotFoundError("Track not found")
    changes = body.model_dump(exclude_unset=True)
    if "mood" in changes and changes["mood"] not in MUSIC_MOODS:
        raise AppError(f"Unknown mood {changes['mood']}")
    for key, value in changes.items():
        setattr(track, key, value)
    await db.flush()
    return track


@router.delete("/{track_id}", response_model=Message)
async def delete_track(track_id: uuid.UUID, db: DB, settings: AppSettings, _: CurrentUser) -> Message:
    track = await db.get(MusicTrack, track_id)
    if track is None:
        raise NotFoundError("Track not found")
    path = track_path(settings, track)
    path.unlink(missing_ok=True)
    title = track.title
    await db.delete(track)
    await log_event(service="MusicService", event="music.deleted", message=f"Track '{title}' deleted", level=LogLevel.WARNING)
    return Message(message=f"Deleted {title}")


@router.get("/{track_id}/file")
async def track_file(track_id: uuid.UUID, db: DB, settings: AppSettings, _: CurrentUser) -> FileResponse:
    track = await db.get(MusicTrack, track_id)
    if track is None:
        raise NotFoundError("Track not found")
    path = track_path(settings, track)
    if not path.exists():
        raise NotFoundError("Audio file missing from assets/audio")
    return FileResponse(path, media_type=track.mime_type)
