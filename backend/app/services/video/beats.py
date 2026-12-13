"""Lightweight tempo / beat-grid detection (no numpy): FFmpeg decodes, Python analyses an RMS-flux envelope.

Good enough for the steady beats of short social clips; returns no grid when the beat is unclear.
"""

import asyncio
import math
import sys
from array import array
from dataclasses import dataclass, replace
from pathlib import Path

RATE = 8000
HOP = 80  # 10 ms analysis frames
MIN_BPM, MAX_BPM = 70.0, 170.0
PREFERRED_BPM = 120.0
MIN_CONFIDENCE = 0.1


@dataclass(frozen=True)
class AudioAnalysis:
    duration: float
    # First moment with real sound (skips leading silence / fade-in).
    content_start: float
    period: float | None = None
    first_beat: float | None = None
    confidence: float = 0.0

    @property
    def bpm(self) -> float | None:
        return round(60.0 / self.period, 1) if self.period else None

    def beat_at_or_after(self, seconds: float) -> float | None:
        if not self.period or self.first_beat is None:
            return None
        k = max(0, math.ceil((seconds - self.first_beat) / self.period - 1e-6))
        return self.first_beat + k * self.period


def _envelope(samples: array, hop: int) -> tuple[list[float], list[float]]:
    rms: list[float] = []
    for start in range(0, len(samples) - hop + 1, hop):
        chunk = samples[start : start + hop]
        rms.append(math.sqrt(sum(x * x for x in chunk) / hop))
    onset = [0.0] + [max(0.0, rms[i] - rms[i - 1]) for i in range(1, len(rms))]
    return rms, onset


def _comb_score(onset: list[float], period: float, phase: float) -> float:
    total, position, n = 0.0, phase, len(onset)
    while position < n:
        index = int(position + 0.5)
        if index < n:
            total += onset[index]
        position += period
    return total


def analyze_samples(samples: array, rate: int = RATE, hop: int = HOP) -> AudioAnalysis | None:
    if len(samples) < rate:
        return None
    rms, onset = _envelope(samples, hop)
    frame_seconds = hop / rate
    duration = len(samples) / rate
    loud = sorted(rms)[int(len(rms) * 0.99)]
    if loud <= 0:
        return None
    content_frame = next((i for i, value in enumerate(rms) if value >= loud * 0.15), 0)
    content_start = content_frame * frame_seconds

    mean = sum(onset) / len(onset)
    centered = [value - mean for value in onset]
    n = len(centered)
    energy = sum(v * v for v in centered) / n
    if energy <= 0:
        return AudioAnalysis(duration=duration, content_start=content_start)

    min_lag = int(60.0 / MAX_BPM / frame_seconds)
    max_lag = int(math.ceil(60.0 / MIN_BPM / frame_seconds))
    best_lag, best_score, best_r = 0, -1.0, 0.0
    for lag in range(min_lag, min(max_lag, n // 2) + 1):
        r = sum(centered[i] * centered[i + lag] for i in range(n - lag)) / (n - lag) / energy
        bpm = 60.0 / (lag * frame_seconds)
        prior = math.exp(-0.5 * (math.log2(bpm / PREFERRED_BPM) / 0.7) ** 2)
        if r * prior > best_score:
            best_lag, best_score, best_r = lag, r * prior, r
    # Chance correlation of noise shrinks with clip length (~1/sqrt(n)); short clips need a clearer beat.
    if best_lag == 0 or best_r < max(MIN_CONFIDENCE, 4.0 / math.sqrt(n)):
        return AudioAnalysis(duration=duration, content_start=content_start, confidence=round(max(0.0, best_r), 3))

    # Refine the period to sub-frame precision with a comb over the whole clip (limits drift).
    best = (0.0, float(best_lag), 0.0)
    step = 0.05
    candidate = best_lag - 1.0
    while candidate <= best_lag + 1.0:
        for phase in range(int(candidate) + 1):
            score = _comb_score(onset, candidate, float(phase))
            if score > best[0]:
                best = (score, candidate, float(phase))
        candidate += step
    _, period_frames, phase_frames = best
    return AudioAnalysis(
        duration=duration,
        content_start=content_start,
        period=period_frames * frame_seconds,
        first_beat=phase_frames * frame_seconds,
        confidence=round(best_r, 3),
    )


async def decode_mono(ffmpeg: str, path: Path, *, seconds: float, start: float = 0.0, rate: int = RATE, timeout: float = 60) -> array:
    process = await asyncio.create_subprocess_exec(
        ffmpeg, "-v", "error", "-ss", f"{max(0.0, start):.3f}", "-t", f"{seconds:.2f}", "-i", str(path),
        "-vn", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        process.kill()
        await process.wait()
        raise RuntimeError(f"Audio decode timed out after {timeout:.0f}s")
    if process.returncode != 0:
        raise RuntimeError(f"Audio decode failed: {stderr.decode('utf-8', 'replace')[-300:]}")
    samples = array("h")
    samples.frombytes(stdout[: len(stdout) - len(stdout) % 2])
    if sys.byteorder == "big":
        samples.byteswap()
    return samples


def shifted(analysis: AudioAnalysis | None, start: float) -> AudioAnalysis | None:
    """Analysis of an excerpt starting at `start`, expressed in whole-track seconds."""

    if analysis is None or start <= 0:
        return analysis
    return replace(
        analysis,
        duration=analysis.duration + start,
        content_start=analysis.content_start + start,
        first_beat=None if analysis.first_beat is None else analysis.first_beat + start,
    )


async def analyze_audio(ffmpeg: str, path: Path, *, seconds: float = 45.0, start: float = 0.0) -> AudioAnalysis | None:
    samples = await decode_mono(ffmpeg, path, seconds=seconds, start=start)
    return shifted(await asyncio.to_thread(analyze_samples, samples), start)
