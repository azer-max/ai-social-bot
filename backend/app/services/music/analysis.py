"""Local "listening notes" for a music track. FFmpeg decodes and measures loudness; pure Python derives the rest.

No AI calls and no numpy. Heuristics, so the numbers mean something:

- loudness: EBU R128 integrated loudness (LUFS) and loudness range (LRA, in LU) from FFmpeg's ebur128 filter.
- silence: 10 ms frames quieter than -50 dBFS at the very start / end of the file.
- start offset ("where the music really kicks in"): the first 0.5 s window that reaches half (-6 dB) of the
  track's typical loud level (75th percentile of 0.5 s windows), moved onto the nearest beat; never later than
  35% of the track, so a long quiet intro is skipped but the track is not gutted.
- tempo / beat clarity: the beat detector in services/video/beats.py over 45 s from the start offset.
- punch: mean positive RMS flux / mean RMS over 10 ms frames. ~0 for a steady tone, high for drums and clicks.
- brightness: power-weighted frequency from the first-difference energy ratio
  E[(x[n]-x[n-1])^2] / E[x^2] = mean of 4*sin^2(pi*f/R) over the spectrum, inverted to Hz
  (exact for a pure tone, a spectral-centroid-like proxy for music).
- energy curve: 1 s RMS (dB) over the playable part; last third vs first third: >= +3 dB "builds",
  <= -3 dB "fades", otherwise "steady" ("calm" when steady and energy <= 2).
- energy 1-5: 0.35 loudness + 0.30 punch + 0.20 tempo + 0.15 brightness, each scaled to 0..1, in five equal bins.
- tags: calm (energy <= 2), energetic (energy >= 4), upbeat (beat at least moderately clear, >= 95 BPM,
  energy >= 3), elegant (energy 2-3, soft punch, not harsh), dramatic (LRA >= 8 LU or builds by >= 6 dB);
  "balanced" when none of these apply.
"""

import asyncio
import math
import re
from array import array
from pathlib import Path
from typing import Any

from app.services.video.beats import HOP, RATE, AudioAnalysis, analyze_samples, decode_mono, shifted

ANALYSIS_VERSION = 1
MAX_SECONDS = 600.0
FRAME = HOP / RATE  # 10 ms
SILENCE_DBFS = -50.0
BRIGHTNESS_RATE = 22050
BRIGHTNESS_SECONDS = 30.0
BEAT_SECONDS = 45.0
MAX_START_FRACTION = 0.35

# Beat-detector confidence thresholds.
CLEAR_BEAT = 0.3
MODERATE_BEAT = 0.15
PUNCH_WINDOW = 5  # 10 ms frames per punch envelope step
# Below this punch the envelope barely moves (sustained tone / pad): any "beat" is an artefact.
MIN_PUNCH_FOR_BEAT = 0.02

# Scaling of each energy ingredient to 0..1.
LOUDNESS_RANGE = (-26.0, -10.0)  # LUFS
PUNCH_RANGE = (0.05, 0.25)
TEMPO_RANGE = (70.0, 150.0)  # BPM
BRIGHTNESS_RANGE = (800.0, 3500.0)  # Hz
ENERGY_WEIGHTS = {"loudness": 0.35, "punch": 0.30, "tempo": 0.20, "brightness": 0.15}
UNKNOWN_TEMPO = 0.3

TAG_ORDER = ["energetic", "dramatic", "upbeat", "elegant", "calm", "balanced"]
TAG_AR = {
    "calm": "هادئة",
    "upbeat": "مبهجة",
    "energetic": "حماسية",
    "elegant": "راقية",
    "dramatic": "درامية",
    "balanced": "متوازنة",
}


def _scale(value: float, low: float, high: float) -> float:
    return min(1.0, max(0.0, (value - low) / (high - low)))


def _db(value: float) -> float:
    return 20 * math.log10(value / 32768.0) if value > 0 else -120.0


def _windows(rms: list[float], size: int) -> list[float]:
    """RMS of consecutive windows of `size` 10 ms frames."""

    out = []
    for start in range(0, len(rms) - size + 1, size):
        chunk = rms[start : start + size]
        out.append(math.sqrt(sum(v * v for v in chunk) / size))
    return out


def frame_rms(samples: array, hop: int = HOP) -> list[float]:
    return [math.sqrt(sum(x * x for x in samples[i : i + hop]) / hop) for i in range(0, len(samples) - hop + 1, hop)]


def silences(rms: list[float]) -> tuple[float, float]:
    """Seconds of silence (< -50 dBFS) at the start and at the end."""

    threshold = 32768.0 * 10 ** (SILENCE_DBFS / 20)
    loud = [i for i, value in enumerate(rms) if value >= threshold]
    if not loud:
        return len(rms) * FRAME, 0.0
    return round(loud[0] * FRAME, 2), round((len(rms) - 1 - loud[-1]) * FRAME, 2)


def kick_in(rms: list[float], lead: float, duration: float) -> float:
    """First 0.5 s window reaching -6 dB of the typical loud level (75th percentile)."""

    windows = _windows(rms, 50)
    first = int(lead / 0.5)
    playable = [w for w in windows[first:] if w > 0]
    if not playable:
        return lead
    reference = sorted(playable)[int(len(playable) * 0.75)]
    index = next((i for i in range(first, len(windows)) if windows[i] >= reference * 0.5), first)
    return min(max(lead, index * 0.5), duration * MAX_START_FRACTION)


def snap_to_beat(start: float, beat: AudioAnalysis | None, lead: float) -> float:
    """Move `start` onto the nearest detected beat that is not inside the leading silence."""

    if beat is None or not beat.period or beat.first_beat is None:
        return start
    candidates = [b for b in (beat.first_beat - beat.period, beat.first_beat) if b >= lead - 1e-6]
    return min(candidates, key=lambda b: abs(b - start)) if candidates else start


def punchiness(rms: list[float]) -> float:
    """Mean rise of the 50 ms envelope relative to its level (50 ms smooths out the random flicker of noise)."""

    envelope = _windows(rms, PUNCH_WINDOW)
    if len(envelope) < 2:
        return 0.0
    mean = sum(envelope) / len(envelope)
    if mean <= 0:
        return 0.0
    flux = sum(max(0.0, envelope[i] - envelope[i - 1]) for i in range(1, len(envelope))) / (len(envelope) - 1)
    return round(flux / mean, 4)


def brightness_hz(samples: array, rate: int = BRIGHTNESS_RATE) -> float:
    if len(samples) < 2:
        return 0.0
    power = sum(x * x for x in samples)
    if power <= 0:
        return 0.0
    diff = sum((samples[i] - samples[i - 1]) ** 2 for i in range(1, len(samples)))
    ratio = min(4.0, diff / power)
    return round(rate / math.pi * math.asin(math.sqrt(ratio) / 2), 1)


def curve_shape(curve_db: list[float]) -> tuple[str, float]:
    """("builds" | "fades" | "steady", last-third minus first-third dB)."""

    if len(curve_db) < 3:
        return "steady", 0.0
    third = len(curve_db) // 3
    first = sum(curve_db[:third]) / third
    last = sum(curve_db[-third:]) / third
    change = round(last - first, 1)
    if change >= 3:
        return "builds", change
    if change <= -3:
        return "fades", change
    return "steady", change


def energy_score(*, loudness: float | None, rms_db: float, punch: float, bpm: float | None, beat_confidence: float, brightness: float) -> float:
    # Without an EBU measurement, RMS dBFS is a close enough stand-in (both ~ -10 for loud masters).
    level = loudness if loudness is not None else rms_db
    tempo = _scale(bpm, *TEMPO_RANGE) if bpm and beat_confidence >= MODERATE_BEAT else UNKNOWN_TEMPO
    parts = {
        "loudness": _scale(level, *LOUDNESS_RANGE),
        "punch": _scale(punch, *PUNCH_RANGE),
        "tempo": tempo,
        "brightness": _scale(brightness, *BRIGHTNESS_RANGE),
    }
    return round(sum(ENERGY_WEIGHTS[k] * v for k, v in parts.items()), 3)


def energy_level(score: float) -> int:
    return min(5, max(1, 1 + int(score * 5)))


def derive_tags(*, energy: int, bpm: float | None, beat_confidence: float, punch: float, brightness: float, loudness_range: float | None, shape: str, change_db: float) -> list[str]:
    tags = set()
    if energy <= 2:
        tags.add("calm")
    if energy >= 4:
        tags.add("energetic")
    if energy >= 3 and bpm and bpm >= 95 and beat_confidence >= MODERATE_BEAT:
        tags.add("upbeat")
    if 2 <= energy <= 3 and punch < (PUNCH_RANGE[0] + PUNCH_RANGE[1]) / 2 and brightness < 3000:
        tags.add("elegant")
    if (loudness_range or 0) >= 8 or (shape == "builds" and change_db >= 6):
        tags.add("dramatic")
    return [t for t in TAG_ORDER if t in tags] or ["balanced"]


def beat_clarity(confidence: float) -> str:
    if confidence >= CLEAR_BEAT:
        return "clear"
    return "moderate" if confidence >= MODERATE_BEAT else "weak"


def brightness_label(hz: float) -> str:
    if hz < 1200:
        return "dark"
    return "warm" if hz < 2500 else "bright"


def notes_from_measurements(
    *,
    duration: float,
    rms: list[float],
    beat: AudioAnalysis | None,
    start: float,
    lead: float,
    tail: float,
    brightness: float,
    loudness: float | None,
    loudness_range: float | None,
) -> dict[str, Any]:
    first, last = int(start / FRAME), max(int(start / FRAME) + 1, len(rms) - int(tail / FRAME))
    playable = rms[first:last]
    curve = [round(_db(v), 1) for v in _windows(playable, 100)]
    shape, change = curve_shape(curve)
    mean_square = sum(v * v for v in playable) / len(playable) if playable else 0.0
    rms_db = round(_db(math.sqrt(mean_square)), 1)
    punch = punchiness(playable)
    bpm = beat.bpm if beat else None
    confidence = beat.confidence if beat else 0.0
    score = energy_score(loudness=loudness, rms_db=rms_db, punch=punch, bpm=bpm, beat_confidence=confidence, brightness=brightness)
    energy = energy_level(score)
    if shape == "steady" and energy <= 2:
        shape = "calm"
    return {
        "version": ANALYSIS_VERSION,
        "duration": round(duration, 2),
        "bpm": bpm,
        "beat_confidence": confidence,
        "beat_clarity": beat_clarity(confidence),
        "loudness_lufs": loudness,
        "loudness_range": loudness_range,
        "rms_db": rms_db,
        "punch": punch,
        "brightness_hz": brightness,
        "brightness": brightness_label(brightness),
        "lead_silence": lead,
        "tail_silence": tail,
        "start_offset": round(start, 2),
        "usable_seconds": round(max(0.0, duration - start - tail), 2),
        "curve": shape,
        "curve_change_db": change,
        "curve_db": curve[:120],
        "energy_score": score,
        "energy": energy,
        "tags": derive_tags(
            energy=energy, bpm=bpm, beat_confidence=confidence, punch=punch, brightness=brightness,
            loudness_range=loudness_range, shape=shape, change_db=change,
        ),
    }


def _float(pattern: str, text: str) -> float | None:
    match = re.search(pattern, text)
    return float(match.group(1)) if match else None


async def loudness(ffmpeg: str, path: Path, timeout: float = 60) -> tuple[float | None, float | None]:
    """(integrated LUFS, loudness range LU) from FFmpeg's ebur128 summary."""

    process = await asyncio.create_subprocess_exec(
        ffmpeg, "-nostats", "-hide_banner", "-t", f"{MAX_SECONDS:.0f}", "-i", str(path), "-vn", "-af", "ebur128=framelog=quiet", "-f", "null", "-",
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        process.kill()
        await process.wait()
        return None, None
    text = stderr.decode("utf-8", "replace")
    summary = text[text.rfind("Summary:") :] if "Summary:" in text else ""
    integrated = _float(r"I:\s+(-?[\d.]+) LUFS", summary)
    # FFmpeg reports -70 LUFS (its gate) for silence.
    if integrated is not None and integrated <= -69.9:
        integrated = None
    return integrated, _float(r"LRA:\s+(-?[\d.]+) LU", summary)


def _measure(samples: array) -> tuple[list[float], float, float, float, float, AudioAnalysis | None]:
    duration = len(samples) / RATE
    rms = frame_rms(samples)
    lead, tail = silences(rms)
    start = kick_in(rms, lead, duration)
    first = int(start * RATE)
    beat = shifted(analyze_samples(samples[first : first + int(BEAT_SECONDS * RATE)]), start)
    if beat is not None and punchiness(rms[int(start / FRAME) :]) < MIN_PUNCH_FOR_BEAT:
        beat = None
    start = snap_to_beat(start, beat, lead)
    return rms, duration, lead, tail, start, beat


async def analyze_track(ffmpeg: str, path: Path) -> dict[str, Any]:
    """Listen to the whole file and return its notes. Raises RuntimeError if it cannot be decoded."""

    samples = await decode_mono(ffmpeg, path, seconds=MAX_SECONDS, timeout=90)
    if len(samples) < RATE:
        raise RuntimeError("Audio is shorter than one second or could not be decoded")
    rms, duration, lead, tail, start, beat = await asyncio.to_thread(_measure, samples)
    excerpt = await decode_mono(ffmpeg, path, seconds=BRIGHTNESS_SECONDS, start=start, rate=BRIGHTNESS_RATE)
    bright = await asyncio.to_thread(brightness_hz, excerpt)
    integrated, lra = await loudness(ffmpeg, path)
    return notes_from_measurements(
        duration=duration, rms=rms, beat=beat, start=start, lead=lead, tail=tail,
        brightness=bright, loudness=integrated, loudness_range=lra,
    )


def describe_ar(notes: dict[str, Any] | None, limit: int = 2) -> str:
    """Short Arabic description, e.g. "هادئة، راقية • 96 BPM"."""

    if not notes:
        return ""
    words = "، ".join(TAG_AR[t] for t in (notes.get("tags") or [])[:limit] if t in TAG_AR)
    bpm = f"{round(notes['bpm'])} BPM" if notes.get("bpm") else ""
    return " • ".join(p for p in (words, bpm) if p)
