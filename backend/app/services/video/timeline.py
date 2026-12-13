"""Render plan: per-photo duration, camera motion, focal point and the transition into the next photo.

Pure and deterministic for a given seed, so the FFmpeg graph built from it is unit-testable.
"""

import math
import random
from dataclasses import dataclass

from app.services.video.beats import AudioAnalysis

# Classic fixed cycle (smart motion off).
MOTIONS = ["zoom_in", "pan_right", "zoom_out", "pan_left", "pan_up", "zoom_in_center"]
ZOOMS = ["zoom_in", "zoom_out"]
HORIZONTAL_PANS = ["pan_left", "pan_right"]
VERTICAL_PANS = ["pan_up", "pan_down"]
# Tasteful xfade transitions used by "mixed"; no flashes, wipes to black or noisy dissolves.
MIXED_TRANSITIONS = ["fade", "smoothleft", "circleopen", "smoothup", "slideleft", "smoothright", "slideup"]

INTRO_STRETCH = 1.35
END_CARD_SECONDS = 2.2
MIN_SOLO_SECONDS = 0.3


@dataclass(frozen=True)
class RenderOptions:
    width: int = 1080
    height: int = 1920
    fps: int = 30
    image_duration: float = 1.35
    transition: str = "fade"
    transition_duration: float = 0.35
    zoom_intensity: float = 0.12
    crf: int = 20
    preset: str = "veryfast"
    audio_bitrate: str = "192k"


@dataclass(frozen=True)
class Clip:
    # Seconds the photo is shown before the transition into the next one starts.
    duration: float
    motion: str = "zoom_in"
    # Transition into the next clip (ignored on the last clip).
    transition: str = "fade"
    focal: tuple[float, float] = (0.5, 0.5)
    # Zoom intensity override; None uses RenderOptions.zoom_intensity.
    zoom: float | None = None
    eased: bool = False


@dataclass(frozen=True)
class Timeline:
    clips: tuple[Clip, ...]
    transition_duration: float
    audio_offset: float = 0.0
    bpm: float | None = None

    @property
    def total(self) -> float:
        return round(sum(c.duration for c in self.clips) + self.transition_duration, 3)


def effective_transition(options: RenderOptions, count: int) -> float:
    if options.transition == "none" or count < 2:
        return 0.0
    return min(options.transition_duration, options.image_duration * 0.6)


def total_duration(options: RenderOptions, count: int) -> float:
    return round(count * options.image_duration + effective_transition(options, count), 3)


def classic_timeline(count: int, options: RenderOptions) -> Timeline:
    transition = MIXED_TRANSITIONS[0] if options.transition == "mixed" else options.transition
    clips = tuple(Clip(duration=options.image_duration, motion=MOTIONS[i % len(MOTIONS)], transition=transition) for i in range(count))
    return Timeline(clips=clips, transition_duration=effective_transition(options, count))


def _safe_focal(focal: tuple[float, float], text_safe: bool) -> tuple[float, float]:
    x = min(max(focal[0], 0.3), 0.7)
    # Text sits near the bottom of branded photos: anchoring at or below centre keeps it in frame.
    y = min(max(focal[1], 0.5), 0.62) if text_safe else min(max(focal[1], 0.3), 0.7)
    return (round(x, 3), round(y, 3))


def _next_motion(rng: random.Random, previous: str, focal: tuple[float, float], text_safe: bool) -> str:
    pans = HORIZONTAL_PANS + ([] if text_safe else VERTICAL_PANS)
    family = pans if previous in ZOOMS or previous == "reveal" else ZOOMS
    if rng.random() < 0.3:
        family = ZOOMS + pans
    choices = [m for m in family if m != previous]
    # Pan towards the subject so the move ends on it.
    wrong_way = "pan_left" if focal[0] > 0.56 else ("pan_right" if focal[0] < 0.44 else None)
    choices = [m for m in choices if m != wrong_way] or choices
    return rng.choice(choices)


def _next_transition(rng: random.Random, previous: str | None) -> str:
    return rng.choice([t for t in MIXED_TRANSITIONS if t != previous])


def _beat_multiple(seconds: float, period: float, minimum: float) -> float:
    beats = max(1, round(seconds / period))
    while beats * period < minimum:
        beats += 1
    return beats * period


def plan_timeline(
    count: int,
    options: RenderOptions,
    *,
    focal_points: list[tuple[float, float]] | None = None,
    audio: AudioAnalysis | None = None,
    smart_motion: bool = True,
    beat_sync: bool = True,
    end_card: bool = False,
    text_safe: bool = False,
    seed: int | None = None,
) -> Timeline:
    """`count` photos (hero first) plus an optional end card appended as the last clip."""

    if count < 1:
        raise ValueError("At least one photo is required")
    total_clips = count + (1 if end_card else 0)
    if not smart_motion and not end_card and not (beat_sync and audio and audio.period):
        timeline = classic_timeline(total_clips, options)
        offset = audio.content_start if audio else 0.0
        return Timeline(clips=timeline.clips, transition_duration=timeline.transition_duration, audio_offset=round(offset, 3))

    rng = random.Random(seed)
    td = effective_transition(options, total_clips)
    minimum = td + MIN_SOLO_SECONDS
    period = audio.period if (beat_sync and audio and audio.period) else None
    base = max(options.image_duration, minimum)
    intro = base * INTRO_STRETCH if smart_motion and count > 1 else base
    if period:
        base, intro = _beat_multiple(base, period, minimum), _beat_multiple(intro, period, minimum)
        closing = _beat_multiple(END_CARD_SECONDS, period, minimum)
    else:
        closing = END_CARD_SECONDS
    focal_points = focal_points or []

    clips: list[Clip] = []
    previous_motion, previous_transition = "", None
    for index in range(count):
        focal = _safe_focal(focal_points[index] if index < len(focal_points) else (0.5, 0.5), text_safe)
        if not smart_motion:
            motion, focal = MOTIONS[index % len(MOTIONS)], (0.5, 0.5)
        elif index == 0:
            motion = "reveal"
        else:
            motion = _next_motion(rng, previous_motion, focal, text_safe)
        if options.transition == "mixed":
            transition = _next_transition(rng, previous_transition)
        else:
            transition = options.transition
        if end_card and index == count - 1:
            transition = "fade" if options.transition != "none" else "none"
        clips.append(Clip(duration=intro if index == 0 else base, motion=motion, transition=transition, focal=focal, eased=smart_motion))
        previous_motion, previous_transition = motion, transition
    if end_card:
        clips.append(Clip(duration=closing, motion="zoom_in", transition="none", zoom=options.zoom_intensity * 0.4, eased=True))

    offset = audio.content_start if audio else 0.0
    if period and audio:
        # Each transition then finishes exactly on a beat.
        beat = audio.beat_at_or_after(max(audio.content_start - 0.05, 0.0) + td) or 0.0
        offset = beat - td
        while offset < 0:
            offset += period
    return Timeline(
        clips=tuple(clips),
        transition_duration=td,
        audio_offset=round(max(0.0, offset), 3),
        bpm=audio.bpm if period and audio else None,
    )


def frames_for(seconds: float, fps: int) -> int:
    return max(1, int(math.floor(seconds * fps + 0.5)))
