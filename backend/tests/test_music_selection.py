"""Random music: no immediate repeats, mood preference with fallback, empty library, and the "another music" button."""

import random
import uuid
from collections import Counter
from types import SimpleNamespace

import pytest

from app.config import get_settings
from app.core.errors import AppError
from app.models.enums import JobSource, JobStatus, StepName, StepStatus
from app.models.music import MusicTrack
from app.models.video import Video
from app.services.jobs import actions
from app.services.jobs.job_service import create_job, get_step
from app.services.music.analysis import ANALYSIS_VERSION
from app.services.music.music_service import ensure_analyzed, needs_analysis, pick_random_track, recent_track_ids
from app.services.music.selection import VideoBrief, brief_for_job, pick_smart_track, score_track, top_fits
from app.services.settings_service import RuntimeSettings, update_runtime_settings
from app.services.telegram import keyboards
from app.services.telegram.bot import TelegramBotService
from app.services.telegram.texts import error_ar, music_line
from app.workers import ai as ai_worker


def _track(mood: str = "Arabic", title: str | None = None) -> SimpleNamespace:
    track_id = uuid.uuid4()
    return SimpleNamespace(id=track_id, title=title or str(track_id)[:6], mood=mood, tags=[])


def test_no_tracks_returns_none():
    assert pick_random_track([], mood="Chill") is None


def test_never_repeats_the_last_track_over_many_picks():
    tracks = [_track() for _ in range(3)]
    rng = random.Random(1)
    last = None
    for _ in range(200):
        picked = pick_random_track(tracks, recent_ids=[last.id] if last else [], rng=rng)
        assert picked is not last
        last = picked


def test_avoids_all_recent_tracks_when_the_library_allows():
    tracks = [_track() for _ in range(6)]
    recent = [t.id for t in tracks[:5]]
    for seed in range(30):
        assert pick_random_track(tracks, recent_ids=recent, rng=random.Random(seed)) is tracks[5]


def test_small_library_lets_the_oldest_recent_track_back_first():
    tracks = [_track() for _ in range(3)]
    newest_first = [tracks[0].id, tracks[1].id, tracks[2].id]
    for seed in range(30):
        assert pick_random_track(tracks, recent_ids=newest_first, rng=random.Random(seed)) is tracks[2]


def test_prefers_the_analysis_mood():
    chill = [_track("Chill"), _track("Chill")]
    tracks = [_track("Arabic"), *chill, _track("Energetic")]
    picks = {pick_random_track(tracks, mood="chill", rng=random.Random(seed)).id for seed in range(40)}
    assert picks == {t.id for t in chill}


def test_empty_mood_falls_back_to_any_track():
    tracks = [_track("Arabic"), _track("Arabic")]
    picks = {pick_random_track(tracks, mood="Cinematic", rng=random.Random(seed)).id for seed in range(40)}
    assert picks == {t.id for t in tracks}


def test_fresh_track_beats_mood_match_that_was_just_used():
    chill, other = _track("Chill"), _track("Arabic")
    assert pick_random_track([chill, other], mood="Chill", recent_ids=[chill.id]) is other


def test_exclude_only_yields_when_nothing_else_exists():
    a, b = _track(), _track()
    assert pick_random_track([a, b], exclude_ids=[a.id], rng=random.Random(3)) is b
    assert pick_random_track([a], exclude_ids=[a.id]) is a


def test_smart_random_is_the_default_selection():
    assert RuntimeSettings().music_selection == "smart"


# --- smart random (track notes) -------------------------------------------------------


def _notes(energy: int, tags: list[str], *, bpm: float | None = 110, confidence: float = 0.4, usable: float = 30.0) -> dict:
    return {
        "version": ANALYSIS_VERSION, "energy": energy, "tags": tags, "bpm": bpm, "beat_confidence": confidence,
        "usable_seconds": usable, "start_offset": 0.5, "duration": usable + 0.5,
    }


def _noted(energy: int, tags: list[str], mood: str = "Arabic", **kwargs) -> SimpleNamespace:
    track = _track(mood)
    track.analysis = _notes(energy, tags, **kwargs)
    return track


def test_brief_maps_the_photo_mood_and_words_to_energy_and_tags():
    assert VideoBrief(mood="Chill").energy_range == (1, 2) and VideoBrief(mood="chill").tags == {"calm"}
    assert VideoBrief(mood="Energetic").energy_range == (4, 5)
    laid_back = brief_for_job({"music_mood": "Fashion", "tone": "Laid-back, confident, and stylish"}, seconds=10, beat_sync=True)
    assert laid_back.energy_range == (2, 4) and {"calm", "elegant", "upbeat"} <= laid_back.tags
    assert VideoBrief(mood=None).energy_range == (2, 4)


def test_score_prefers_matching_energy_and_tags():
    calm, hype = _noted(1, ["calm"]), _noted(5, ["energetic", "upbeat"])
    chill, energetic = VideoBrief(mood="Chill", seconds=10), VideoBrief(mood="Energetic", seconds=10)
    assert score_track(calm, chill)[0] > score_track(hype, chill)[0]
    assert score_track(hype, energetic)[0] > score_track(calm, energetic)[0]


def test_score_prefers_tracks_long_enough_after_the_start_offset():
    brief = VideoBrief(mood="Trending", seconds=20)
    long_track, short_track = _noted(4, ["upbeat"], usable=25), _noted(4, ["upbeat"], usable=10)
    assert score_track(long_track, brief)[1]["length"] == 1.0
    assert score_track(short_track, brief)[1]["length"] == pytest.approx(0.5)
    assert score_track(long_track, brief)[0] > score_track(short_track, brief)[0]


def test_clear_beat_only_matters_with_beat_sync():
    clear, unclear = _noted(4, ["upbeat"], confidence=0.5), _noted(4, ["upbeat"], bpm=None, confidence=0.05)
    synced, free = VideoBrief(mood="Trending", seconds=10, beat_sync=True), VideoBrief(mood="Trending", seconds=10, beat_sync=False)
    assert score_track(clear, synced)[0] > score_track(unclear, synced)[0]
    assert score_track(clear, free)[0] == score_track(unclear, free)[0]


def test_unanalysed_tracks_stay_selectable_with_a_neutral_fit():
    plain = _track("Chill")
    assert score_track(plain, VideoBrief(mood="Chill"))[0] == pytest.approx(0.55)
    assert score_track(_track("Arabic"), VideoBrief(mood="Chill"))[0] == pytest.approx(0.45)


def test_top_fits_keep_ties_and_drop_poor_fits():
    a, b, c, d, e = (_track() for _ in range(5))
    assert [t for t, _ in top_fits([(a, 0.9), (b, 0.8), (c, 0.8), (d, 0.8), (e, 0.3)])] == [a, b, c, d]
    assert [t for t, _ in top_fits([(a, 0.9), (b, 0.5), (c, 0.4)])] == [a]


def test_smart_pick_is_random_among_good_fits_only():
    good = [_noted(1, ["calm"]), _noted(2, ["calm", "elegant"]), _noted(2, ["calm"])]
    bad = [_noted(5, ["energetic", "upbeat"]) for _ in range(6)]
    brief = VideoBrief(mood="Chill", seconds=10)
    picks = [pick_smart_track(good + bad, brief, rng=random.Random(seed))[0] for seed in range(300)]
    assert {t.id for t in picks} == {t.id for t in good}


def test_smart_pick_is_weighted_by_fit():
    best, okay, weak = _noted(4, ["energetic", "upbeat"]), _noted(3, ["upbeat"]), _noted(3, [], bpm=None)
    brief = VideoBrief(mood="Energetic", seconds=10)
    counts = Counter(pick_smart_track([best, okay, weak], brief, rng=random.Random(seed))[0].id for seed in range(3000))
    # best 0.9 and okay 0.66 are top fits (weights 0.81 : 0.44); weak (0.41) is too far below the best.
    assert counts[best.id] > counts[okay.id] > 600
    assert counts[weak.id] == 0


def test_smart_pick_keeps_the_no_repeat_rule_and_exclusions():
    tracks = [_noted(4, ["upbeat"]) for _ in range(6)]
    brief = VideoBrief(mood="Trending", seconds=10)
    recent = [t.id for t in tracks[:5]]
    for seed in range(30):
        assert pick_smart_track(tracks, brief, recent_ids=recent, rng=random.Random(seed))[0] is tracks[5]
    a, b = tracks[:2]
    assert pick_smart_track([a, b], brief, exclude_ids=[a.id], rng=random.Random(1))[0] is b
    assert pick_smart_track([], brief) is None


def test_music_line_mentions_the_track_in_arabic():
    track = _track(title="Nile <Nights>")
    track.analysis = _notes(1, ["calm"], bpm=96.2)
    assert music_line(track) == "🎵 الموسيقى: <b>Nile &lt;Nights&gt;</b> — هادئة • 96 BPM"
    assert music_line(SimpleNamespace(title="Raw", analysis=None)) == "🎵 الموسيقى: <b>Raw</b>"
    assert music_line(None) == "🔇 بدون موسيقى"


def test_ready_keyboard_has_another_music_button():
    markup = keyboards.ready_keyboard("00000000-0000-0000-0000-000000000000", "http://localhost:3000")
    buttons = {b.text: b.callback_data.split(":")[0] for row in markup.inline_keyboard for b in row}
    assert buttons["🎵 موسيقى أخرى"] == "remusic"


def test_music_errors_are_arabic():
    assert "assets/audio" in error_ar("Music library is empty")
    assert "أغنية واحدة" in error_ar("Only one music track is available")


# --- database-backed -----------------------------------------------------------


def _audio_file(name: str, mood: str = "Arabic") -> str:
    folder = get_settings().audio_path / mood
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(b"not really audio")
    return f"{mood}/{name}"


async def _library(db, count: int, mood: str = "Arabic") -> list[MusicTrack]:
    tracks = []
    for i in range(count):
        track = MusicTrack(title=f"Song {i}", file=_audio_file(f"song_{uuid.uuid4().hex[:6]}.mp3", mood), mood=mood, tags=[], active=True, duration=20.0)
        db.add(track)
        tracks.append(track)
    await db.flush()
    return tracks


@pytest.fixture(autouse=True)
def clean_audio_root():
    import shutil

    root = get_settings().audio_path
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)
    yield
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def rerenders(monkeypatch):
    calls: list[tuple] = []

    async def fake_rerender(job_id, notify=False):
        calls.append((job_id, notify))

    monkeypatch.setattr(actions, "enqueue_rerender", fake_rerender)
    return calls


async def _ready_job(db, track: MusicTrack | None = None):
    job = await create_job(db, source=JobSource.TELEGRAM, language="English", image_count=2, telegram_chat_id=77)
    job.status = JobStatus.READY_FOR_REVIEW
    job.music_track_id = track.id if track else None
    job.analysis = {"music_mood": "Arabic"}
    db.add(Video(job_id=job.id, status="READY", is_current=True, music_track_id=job.music_track_id))
    await db.commit()
    return job


async def test_recent_track_ids_are_newest_first_and_unique(db):
    tracks = await _library(db, 3)
    job = await create_job(db, source=JobSource.DASHBOARD, language="English")
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    for minutes, track in [(3, tracks[0]), (2, tracks[1]), (1, tracks[0])]:
        db.add(Video(job_id=job.id, status="READY", is_current=False, music_track_id=track.id, created_at=now - timedelta(minutes=minutes)))
    await db.commit()
    assert await recent_track_ids(db) == [str(tracks[0].id), str(tracks[1].id)]


async def test_select_music_step_is_random_and_makes_no_ai_call(db, monkeypatch):
    tracks = await _library(db, 4)

    class NoGemini:
        def __init__(self, *args, **kwargs):
            raise AssertionError("random music selection must not call Gemini")

    monkeypatch.setattr(ai_worker, "GeminiService", NoGemini)
    job = await create_job(db, source=JobSource.DASHBOARD, language="English", image_count=1)
    job.analysis = {"music_mood": "Cinematic"}
    await db.commit()

    track = await ai_worker.step_select_music(db, job, RuntimeSettings(), get_settings())

    assert track is not None and track.id in {t.id for t in tracks}
    assert job.music_track_id == track.id


async def test_select_music_registers_new_files_and_skips_missing_ones(db, monkeypatch):
    async def no_probe(settings, path):
        return None

    monkeypatch.setattr("app.services.music.music_service._duration", no_probe)
    ghost = MusicTrack(title="Ghost", file="Arabic/deleted.mp3", mood="Arabic", tags=[], active=True)
    db.add(ghost)
    _audio_file("dropped_in.mp3", "Chill")
    job = await create_job(db, source=JobSource.DASHBOARD, language="English", image_count=1)
    await db.commit()

    track = await ai_worker.step_select_music(db, job, RuntimeSettings(), get_settings())

    assert track is not None and track.file == "Chill/dropped_in.mp3" and track.mood == "Chill"


async def test_select_music_with_empty_library_returns_none(db):
    job = await create_job(db, source=JobSource.DASHBOARD, language="English", image_count=1)
    await db.commit()
    assert await ai_worker.step_select_music(db, job, RuntimeSettings(), get_settings()) is None


async def test_change_music_picks_a_different_track_and_rerenders_only_the_video(db, rerenders):
    tracks = await _library(db, 3)
    job = await _ready_job(db, tracks[0])

    for _ in range(5):
        before = job.music_track_id
        job.status = JobStatus.READY_FOR_REVIEW
        track = await actions.change_music(db, job)
        assert track.id != before and job.music_track_id == track.id

    assert job.status == JobStatus.QUEUED
    assert rerenders[-1] == (job.id, True)
    assert (await get_step(db, job.id, StepName.RENDER_VIDEO)).status == StepStatus.PENDING


async def test_change_music_with_empty_library_or_one_track(db, rerenders):
    job = await _ready_job(db)
    with pytest.raises(AppError, match="Music library is empty"):
        await actions.change_music(db, job)

    (only,) = await _library(db, 1)
    job.music_track_id = only.id
    with pytest.raises(AppError, match="Only one music track"):
        await actions.change_music(db, job)
    assert rerenders == []


async def test_change_music_needs_a_video(db, rerenders):
    await _library(db, 2)
    job = await create_job(db, source=JobSource.TELEGRAM, language="English", image_count=2)
    await db.commit()
    with pytest.raises(AppError, match="no rendered video"):
        await actions.change_music(db, job)


class FakeBot:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send_message(self, **kwargs):
        self.sent.append(kwargs)


def _bot() -> TelegramBotService:
    service = object.__new__(TelegramBotService)
    service.settings = get_settings()
    service.application = SimpleNamespace(bot=FakeBot())
    return service


async def test_remusic_button_rerenders_with_new_track(db, rerenders):
    tracks = await _library(db, 2)
    job = await _ready_job(db, tracks[0])
    bot = _bot()

    notice = await bot._handle_callback(db, SimpleNamespace(message=SimpleNamespace(chat_id=77)), "remusic", job)

    assert notice == "تم البدء"
    assert job.music_track_id == tracks[1].id
    assert rerenders == [(job.id, True)]
    assert "موسيقى أخرى" in bot.application.bot.sent[-1]["text"]


async def test_remusic_button_explains_empty_library_in_arabic(db, rerenders):
    job = await _ready_job(db)
    bot = _bot()

    notice = await bot._handle_callback(db, SimpleNamespace(message=SimpleNamespace(chat_id=77)), "remusic", job)

    assert notice == "لا توجد موسيقى"
    text = bot.application.bot.sent[-1]["text"]
    assert "لا توجد ملفات موسيقى" in text and str(get_settings().audio_path) in text
    assert rerenders == []


async def test_music_selection_setting_round_trip(db):
    runtime = await update_runtime_settings(db, {"music_selection": "any", "video_transition": "mixed"})
    assert runtime.music_selection == "any" and runtime.video_transition == "mixed"
    with pytest.raises(ValueError):
        await update_runtime_settings(db, {"music_selection": "loud"})


# --- smart random, database-backed ------------------------------------------------------


async def _noted_library(db, specs: list[tuple[int, list[str]]]) -> list[MusicTrack]:
    tracks = []
    for i, (energy, tags) in enumerate(specs):
        track = MusicTrack(
            title=f"Noted {i}", file=_audio_file(f"noted_{uuid.uuid4().hex[:6]}.mp3"), mood="Arabic", tags=[], active=True,
            duration=30.5, analysis=_notes(energy, tags),
        )
        db.add(track)
        tracks.append(track)
    await db.flush()
    return tracks


async def test_select_music_step_uses_the_track_notes(db, monkeypatch):
    calm = await _noted_library(db, [(1, ["calm"]), (2, ["calm", "elegant"])])
    await _noted_library(db, [(5, ["energetic", "upbeat"])] * 3)
    monkeypatch.setattr(ai_worker, "GeminiService", None)
    picked = set()
    for _ in range(12):
        job = await create_job(db, source=JobSource.DASHBOARD, language="English", image_count=6)
        job.analysis = {"music_mood": "Chill", "tone": "calm and soft"}
        await db.commit()
        track = await ai_worker.step_select_music(db, job, RuntimeSettings(), get_settings())
        assert track.id in {t.id for t in calm}
        picked.add(track.id)
    assert len(picked) == 2


async def test_change_music_picks_another_suitable_track(db, rerenders):
    good = await _noted_library(db, [(4, ["energetic", "upbeat"])] * 3)
    await _noted_library(db, [(1, ["calm"])] * 3)
    job = await _ready_job(db, good[0])
    job.analysis = {"music_mood": "Energetic"}
    await db.commit()
    track = await actions.change_music(db, job, RuntimeSettings())
    assert track.id in {t.id for t in good[1:]}


async def test_missing_notes_are_analysed_once_and_failures_wait(db, tmp_path):
    import shutil
    import subprocess

    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    folder = get_settings().audio_path / "Chill"
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "aevalsrc='0.9*sin(2*PI*90*t)*exp(-30*mod(t\\,0.5))':d=8:s=44100", str(folder / "clicks.wav")],
        check=True, capture_output=True, timeout=60,
    )
    real = MusicTrack(title="Clicks", file="Chill/clicks.wav", mood="Chill", tags=[], active=True)
    broken = MusicTrack(title="Broken", file=_audio_file("broken.mp3"), mood="Arabic", tags=[], active=True)
    db.add_all([real, broken])
    await db.flush()

    assert await ensure_analyzed(db, get_settings(), [real, broken]) == 2
    assert real.analysis["bpm"] == pytest.approx(120, abs=2) and real.analysis_error is None and real.analyzed_at
    assert broken.analysis is None and broken.analysis_error
    assert not needs_analysis(real) and not needs_analysis(broken)
    assert await ensure_analyzed(db, get_settings(), [real, broken]) == 0
    assert await ensure_analyzed(db, get_settings(), [broken], force=True) == 1


async def test_sent_video_caption_mentions_the_music_within_telegrams_limit(db):
    from app.models.caption import Caption
    from app.services.telegram.notifier import TelegramNotifier

    (track,) = await _noted_library(db, [(1, ["calm"])])
    job = await _ready_job(db, track)
    video = Video(job_id=job.id, status="READY", is_current=False, music_track_id=track.id)
    notifier = TelegramNotifier(db, settings=get_settings(), storage=None)
    caption = Caption(job_id=job.id, hook="Hook", caption="x" * 2000, cta="", hashtags=["#a"])

    text = await notifier.video_text(job, video, caption)
    assert len(text) <= 1024 and text.endswith("🎵 الموسيقى: <b>Noted 0</b> — هادئة • 110 BPM")
    assert (await notifier.video_text(job, Video(job_id=job.id, status="READY"), None)).endswith("🔇 بدون موسيقى")
