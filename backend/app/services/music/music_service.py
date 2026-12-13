"""Music library: files live in assets/audio/, metadata in music_tracks."""

import logging
import mimetypes
import random
import re
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.errors import AppError
from app.models.base import utcnow
from app.models.job import Job
from app.models.music import MUSIC_MOODS, MusicTrack
from app.models.video import Video
from app.services.music.analysis import analyze_track
from app.services.music.selection import VideoBrief, matches_mood, pick_smart_track, track_notes
from app.services.video.ffmpeg import FFmpegError, probe

logger = logging.getLogger(__name__)

AUDIO_EXTENSIONS = {".mp3", ".m4a", ".aac", ".wav", ".ogg"}
# How many of the latest renders' tracks a random pick tries not to repeat.
RECENT_TRACKS = 5


def track_path(settings: Settings, track: MusicTrack) -> Path:
    path = (settings.audio_path / track.file).resolve()
    if settings.audio_path not in path.parents:
        raise AppError("Invalid music file path")
    return path


def _mood_from_path(relative: Path) -> str:
    for part in relative.parts[:-1]:
        for mood in MUSIC_MOODS:
            if part.lower() == mood.lower():
                return mood
    return "Trending"


def _title_from_filename(name: str) -> str:
    stem = Path(name).stem
    return re.sub(r"[_\-]+", " ", stem).strip().title() or "Untitled"


async def _duration(settings: Settings, path: Path) -> float | None:
    try:
        return (await probe(settings.ffprobe_path, path)).duration
    except (FFmpegError, OSError) as exc:
        logger.warning("Could not probe %s: %s", path, exc)
        return None


async def scan_library(session: AsyncSession, settings: Settings) -> int:
    """Register audio files placed in assets/audio/ (subfolder name = mood)."""

    root = settings.audio_path
    root.mkdir(parents=True, exist_ok=True)
    known = set((await session.execute(select(MusicTrack.file))).scalars().all())
    added = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in AUDIO_EXTENSIONS:
            continue
        relative = path.relative_to(root)
        if str(relative) in known:
            continue
        session.add(
            MusicTrack(
                title=_title_from_filename(path.name),
                file=str(relative),
                mime_type=mimetypes.guess_type(path.name)[0] or "audio/mpeg",
                size=path.stat().st_size,
                duration=await _duration(settings, path),
                mood=_mood_from_path(relative),
                tags=[],
                active=True,
            )
        )
        added += 1
    await session.flush()
    return added


async def save_upload(
    session: AsyncSession,
    settings: Settings,
    *,
    filename: str,
    data: bytes,
    title: str | None,
    artist: str | None,
    mood: str,
    genre: str | None,
    language: str | None,
    tags: list[str],
) -> MusicTrack:
    suffix = Path(filename).suffix.lower()
    if suffix not in AUDIO_EXTENSIONS:
        raise AppError(f"Unsupported audio type {suffix}. Use {', '.join(sorted(AUDIO_EXTENSIONS))}")
    if mood not in MUSIC_MOODS:
        raise AppError(f"Unknown mood {mood}")
    safe_stem = re.sub(r"[^a-zA-Z0-9_\-]+", "_", Path(filename).stem).strip("_") or "track"
    folder = settings.audio_path / mood.lower()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{safe_stem}{suffix}"
    counter = 1
    while target.exists():
        target = folder / f"{safe_stem}_{counter}{suffix}"
        counter += 1
    target.write_bytes(data)
    track = MusicTrack(
        title=title or _title_from_filename(filename),
        artist=artist,
        file=str(target.relative_to(settings.audio_path)),
        mime_type=mimetypes.guess_type(target.name)[0] or "audio/mpeg",
        size=len(data),
        duration=await _duration(settings, target),
        mood=mood,
        genre=genre,
        language=language,
        tags=tags,
        active=True,
    )
    session.add(track)
    await session.flush()
    return await analyze_and_store(session, settings, track)


async def active_tracks(session: AsyncSession) -> list[MusicTrack]:
    return list(
        (await session.execute(select(MusicTrack).where(MusicTrack.active.is_(True)).order_by(MusicTrack.title)))
        .scalars()
        .all()
    )


def describe_track(track: MusicTrack) -> str:
    """e.g. "upbeat, energetic • 105 BPM • energy 4/5"; empty without notes."""

    notes = track_notes(track)
    if notes is None:
        return ""
    parts = [", ".join(notes.get("tags") or [])]
    if notes.get("bpm"):
        parts.append(f"{round(notes['bpm'])} BPM")
    parts.append(f"energy {notes.get('energy')}/5")
    return " • ".join(p for p in parts if p)


def tracks_for_prompt(tracks: list[MusicTrack]) -> list[dict[str, Any]]:
    out = []
    for t in tracks:
        item: dict[str, Any] = {"id": str(t.id), "title": t.title, "mood": t.mood, "genre": t.genre, "tags": t.tags or []}
        notes = track_notes(t)
        if notes:
            item["notes"] = {k: notes.get(k) for k in ("bpm", "energy", "tags", "curve", "usable_seconds")}
        out.append(item)
    return out


def _matches_mood(track: MusicTrack, wanted: str) -> bool:
    return matches_mood(track, wanted)


def pick_random_track(
    tracks: list[MusicTrack],
    *,
    mood: str | None = None,
    recent_ids: list[Any] | tuple[Any, ...] = (),
    exclude_ids: list[Any] | tuple[Any, ...] = (),
    rng: random.Random | None = None,
) -> MusicTrack | None:
    """Random track, preferring `mood`, skipping `exclude_ids` and the most recent tracks.

    `recent_ids` is newest first. When the library is too small to avoid all of them,
    the oldest entries are allowed again first, so the latest track is the last to repeat.
    Avoiding repeats beats matching the mood; `exclude_ids` only yields if nothing else exists.
    """

    if not tracks:
        return None
    rng = rng or random.Random()
    excluded = {str(x) for x in exclude_ids if x}
    pool = [t for t in tracks if str(t.id) not in excluded] or list(tracks)
    wanted = (mood or "").strip().lower()
    mood_pool = [t for t in pool if _matches_mood(t, wanted)] if wanted else []
    recent = list(dict.fromkeys(str(x) for x in recent_ids if x))
    for window in range(len(recent), -1, -1):
        blocked = set(recent[:window])
        for candidates in (mood_pool, pool):
            fresh = [t for t in candidates if str(t.id) not in blocked]
            if fresh:
                return rng.choice(fresh)
    return rng.choice(pool)


async def recent_track_ids(session: AsyncSession, limit: int = RECENT_TRACKS) -> list[str]:
    """Tracks used by the latest renders across all jobs, newest first."""

    rows = (
        await session.execute(
            select(Video.music_track_id).where(Video.music_track_id.is_not(None)).order_by(Video.created_at.desc()).limit(limit * 3)
        )
    ).scalars().all()
    return list(dict.fromkeys(str(r) for r in rows))[:limit]


async def analyze_and_store(session: AsyncSession, settings: Settings, track: MusicTrack) -> MusicTrack:
    """Listen to the track (local FFmpeg + Python, no AI) and save its notes, or the reason it failed."""

    try:
        notes = await analyze_track(settings.ffmpeg_path, track_path(settings, track))
    except (RuntimeError, OSError, AppError) as exc:
        logger.warning("Could not analyse %s: %s", track.file, exc)
        track.analysis_error = str(exc)[:500] or exc.__class__.__name__
    else:
        track.analysis = notes
        track.analysis_error = None
        track.duration = track.duration or notes["duration"]
    track.analyzed_at = utcnow()
    await session.flush()
    return track


def needs_analysis(track: MusicTrack) -> bool:
    """No current notes, and not already tried and failed (failures wait for an explicit re-analyse)."""

    return track_notes(track) is None and not (track.analysis_error and track.analysis is None)


async def ensure_analyzed(session: AsyncSession, settings: Settings, tracks: list[MusicTrack], *, force: bool = False) -> int:
    count = 0
    for track in tracks:
        if force or needs_analysis(track):
            await analyze_and_store(session, settings, track)
            count += 1
    return count


async def playable_tracks(session: AsyncSession, settings: Settings) -> list[MusicTrack]:
    """Active tracks whose file is on disk; files newly dropped into assets/audio/ are registered and analysed first."""

    try:
        await scan_library(session, settings)
    except OSError as exc:
        logger.warning("Music library scan failed: %s", exc)
    playable = []
    for track in await active_tracks(session):
        try:
            if track_path(settings, track).is_file():
                playable.append(track)
        except AppError:
            continue
    await ensure_analyzed(session, settings, playable)
    return playable


def pick_track(
    tracks: list[MusicTrack],
    *,
    mode: str,
    brief: VideoBrief,
    recent_ids: list[Any] | tuple[Any, ...] = (),
    exclude_ids: list[Any] | tuple[Any, ...] = (),
) -> MusicTrack | None:
    """smart: weighted random among the best fits; random: random of the mood; any: random of everything."""

    if mode == "smart":
        picked = pick_smart_track(tracks, brief, recent_ids=recent_ids, exclude_ids=exclude_ids)
        return picked[0] if picked else None
    mood = None if mode == "any" else brief.mood
    return pick_random_track(tracks, mood=mood, recent_ids=recent_ids, exclude_ids=exclude_ids)


async def choose_track(
    session: AsyncSession,
    settings: Settings,
    *,
    mode: str,
    brief: VideoBrief,
    exclude_ids: list[Any] | tuple[Any, ...] = (),
) -> MusicTrack | None:
    tracks = await playable_tracks(session, settings)
    return pick_track(tracks, mode=mode, brief=brief, recent_ids=await recent_track_ids(session), exclude_ids=exclude_ids)


def match_by_mood(tracks: list[MusicTrack], mood: str | None, rng: random.Random | None = None) -> MusicTrack | None:
    if not tracks:
        return None
    rng = rng or random.Random()
    if mood:
        wanted = mood.strip().lower()
        matches = [t for t in tracks if _matches_mood(t, wanted)]
        if matches:
            return rng.choice(matches)
    return rng.choice(tracks)


def resolve_recommendation(tracks: list[MusicTrack], recommendation: dict[str, Any], fallback_mood: str | None) -> MusicTrack | None:
    track_id = str(recommendation.get("track_id") or "")
    by_id = {str(t.id): t for t in tracks}
    if track_id in by_id:
        return by_id[track_id]
    return match_by_mood(tracks, recommendation.get("mood") or fallback_mood)


def analysis_mood(job: Job) -> str | None:
    if not job.analysis:
        return None
    mood = job.analysis.get("music_mood")
    return str(mood) if mood else None
