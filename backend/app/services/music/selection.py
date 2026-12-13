"""Smart random music: score how well each track's listening notes fit the video, then pick at random,
weighted by fit, among the best fits. No AI calls.

Fit (0..1) is a weighted mean of:
- energy (0.35): the track's energy 1-5 inside the range wanted for the photos' mood -> 1, else -0.4 per step away.
- tags (0.20): share of the wanted character tags (calm / upbeat / energetic / elegant / dramatic) the track has.
- length (0.20): playable seconds after the start offset / planned video length (1 when long enough, less if it must loop).
- beat (0.15, only with beat sync on): beat-detector confidence, full marks from a clear beat (>= 0.3).
- folder (0.10): the track sits in the folder of the photos' mood (assets/audio/<Mood>/).
Tracks without notes get a neutral 0.5 (+ folder) so they stay selectable.

The wanted energy range and tags come from the photo analysis "music_mood" (MOOD_PROFILES), nudged by words
in its tone / style / theme (KEYWORD_TAGS): calm words lower the range by one, energetic words raise it.
"""

import math
import random
from dataclasses import dataclass, field
from typing import Any

from app.services.music.analysis import ANALYSIS_VERSION, CLEAR_BEAT

MOOD_PROFILES: dict[str, tuple[tuple[int, int], tuple[str, ...]]] = {
    "Luxury": ((2, 3), ("elegant", "calm")),
    "Travel": ((3, 4), ("upbeat",)),
    "Energetic": ((4, 5), ("energetic", "upbeat")),
    "Cinematic": ((2, 4), ("dramatic",)),
    "Chill": ((1, 2), ("calm",)),
    "Fashion": ((3, 4), ("upbeat", "elegant")),
    "Business": ((2, 3), ("elegant", "balanced")),
    "Arabic": ((2, 4), ()),
    "Trending": ((3, 5), ("upbeat", "energetic")),
    "Dramatic": ((3, 5), ("dramatic",)),
}
DEFAULT_PROFILE: tuple[tuple[int, int], tuple[str, ...]] = ((2, 4), ())

KEYWORD_TAGS: dict[str, tuple[str, ...]] = {
    "calm": ("calm", "relax", "laid-back", "laid back", "serene", "soft", "peaceful", "cozy", "minimal", "gentle"),
    "elegant": ("luxur", "elegan", "premium", "sophisticat", "chic", "classy", "stylish", "refined", "confident"),
    "upbeat": ("fun", "playful", "trendy", "casual", "cheerful", "happy", "vibrant", "youthful", "friendly"),
    "energetic": ("energetic", "bold", "dynamic", "exciting", "sport", "powerful", "hype", "intense"),
    "dramatic": ("dramatic", "cinematic", "epic", "moody", "mysterious"),
}
ANALYSIS_TEXT_KEYS = ("tone", "style", "theme")

WEIGHTS = {"energy": 0.35, "tags": 0.20, "length": 0.20, "beat": 0.15, "folder": 0.10}
UNANALYSED_FIT = 0.5
# "Top fits": at least this many tracks (ties included) ...
TOP_MIN = 3
# ... or the best third of the library, never more than this far below the best fit.
TOP_MARGIN = 0.25


@dataclass(frozen=True)
class VideoBrief:
    mood: str | None = None
    words: str = ""
    seconds: float = 0.0
    beat_sync: bool = True
    energy_range: tuple[int, int] = field(init=False)
    tags: frozenset[str] = field(init=False)

    def __post_init__(self) -> None:
        (low, high), tags = MOOD_PROFILES.get(_canonical_mood(self.mood) or "", DEFAULT_PROFILE)
        wanted = set(tags)
        text = self.words.lower()
        for tag, keywords in KEYWORD_TAGS.items():
            if any(k in text for k in keywords):
                wanted.add(tag)
        if "calm" in wanted and "calm" not in tags:
            low = max(1, low - 1)
        if "energetic" in wanted and "energetic" not in tags:
            high = min(5, high + 1)
        object.__setattr__(self, "energy_range", (low, high))
        object.__setattr__(self, "tags", frozenset(wanted))


def _canonical_mood(mood: str | None) -> str | None:
    if not mood:
        return None
    wanted = mood.strip().lower()
    return next((m for m in MOOD_PROFILES if m.lower() == wanted), mood.strip())


def brief_for_job(analysis: dict[str, Any] | None, *, seconds: float, beat_sync: bool) -> VideoBrief:
    analysis = analysis or {}
    mood = analysis.get("music_mood")
    words = " ".join(str(analysis.get(k) or "") for k in ANALYSIS_TEXT_KEYS)
    return VideoBrief(mood=str(mood) if mood else None, words=words, seconds=seconds, beat_sync=beat_sync)


def track_notes(track: Any) -> dict[str, Any] | None:
    notes = getattr(track, "analysis", None)
    return notes if notes and notes.get("version") == ANALYSIS_VERSION else None


def matches_mood(track: Any, mood: str | None) -> bool:
    if not mood:
        return False
    wanted = mood.strip().lower()
    return track.mood.lower() == wanted or wanted in [x.lower() for x in track.tags or []]


def score_track(track: Any, brief: VideoBrief) -> tuple[float, dict[str, float]]:
    """(fit 0..1, per-criterion parts)."""

    folder = 1.0 if matches_mood(track, brief.mood) else 0.0
    notes = track_notes(track)
    if notes is None:
        return round(UNANALYSED_FIT * (1 - WEIGHTS["folder"]) + WEIGHTS["folder"] * folder, 3), {"folder": folder}
    low, high = brief.energy_range
    energy = int(notes.get("energy") or 3)
    distance = max(0, low - energy, energy - high)
    have = set(notes.get("tags") or [])
    tags = len(have & brief.tags) / min(2, len(brief.tags)) if brief.tags else 0.5
    usable = float(notes.get("usable_seconds") or 0.0)
    parts = {
        "energy": max(0.0, 1.0 - 0.4 * distance),
        "tags": min(1.0, tags),
        "length": 1.0 if brief.seconds <= 0 else min(1.0, usable / brief.seconds),
        "folder": folder,
    }
    if brief.beat_sync:
        parts["beat"] = min(1.0, float(notes.get("beat_confidence") or 0.0) / CLEAR_BEAT) if notes.get("bpm") else 0.0
    total = sum(WEIGHTS[k] for k in parts)
    return round(sum(WEIGHTS[k] * v for k, v in parts.items()) / total, 3), {k: round(v, 3) for k, v in parts.items()}


def without_recent(pool: list[Any], recent_ids: list[Any] | tuple[Any, ...]) -> list[Any]:
    """`pool` minus as many of the newest `recent_ids` as possible (the oldest are let back first)."""

    recent = list(dict.fromkeys(str(x) for x in recent_ids if x))
    for window in range(len(recent), -1, -1):
        blocked = set(recent[:window])
        fresh = [t for t in pool if str(t.id) not in blocked]
        if fresh:
            return fresh
    return pool


def top_fits(scored: list[tuple[Any, float]]) -> list[tuple[Any, float]]:
    ranked = sorted(scored, key=lambda pair: pair[1], reverse=True)
    if not ranked:
        return []
    keep = max(TOP_MIN, math.ceil(len(ranked) / 3))
    cutoff = max(ranked[min(keep, len(ranked)) - 1][1], ranked[0][1] - TOP_MARGIN)
    return [pair for pair in ranked if pair[1] >= cutoff]


def pick_smart_track(
    tracks: list[Any],
    brief: VideoBrief,
    *,
    recent_ids: list[Any] | tuple[Any, ...] = (),
    exclude_ids: list[Any] | tuple[Any, ...] = (),
    rng: random.Random | None = None,
) -> tuple[Any, float] | None:
    """(track, fit). Weighted random (fit squared) among the top fits of the tracks not used recently."""

    if not tracks:
        return None
    rng = rng or random.Random()
    excluded = {str(x) for x in exclude_ids if x}
    pool = without_recent([t for t in tracks if str(t.id) not in excluded] or list(tracks), recent_ids)
    finalists = top_fits([(t, score_track(t, brief)[0]) for t in pool])
    weights = [max(score, 0.01) ** 2 for _, score in finalists]
    return rng.choices(finalists, weights=weights, k=1)[0]
