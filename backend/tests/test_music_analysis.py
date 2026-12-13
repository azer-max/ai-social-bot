"""Track listening notes from synthetic audio made with FFmpeg (sine, noise, clicks), and the music start offset."""

import math
import shutil
import subprocess
from array import array
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.music import analysis as music_analysis
from app.services.music.analysis import (
    ANALYSIS_VERSION,
    analyze_track,
    brightness_hz,
    curve_shape,
    derive_tags,
    describe_ar,
    energy_level,
    snap_to_beat,
)
from app.services.video.beats import AudioAnalysis, analyze_audio, shifted
from app.services.video.command_builder import build_render_command
from app.services.video.renderer import music_start
from app.services.video.timeline import RenderOptions, plan_timeline

HAS_FFMPEG = bool(shutil.which("ffmpeg"))
needs_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")

CLICKS = "0.9*sin(2*PI*90*t)*exp(-30*mod(t\\,60/{bpm}))"


def _render(tmp_path: Path, name: str, *lavfi: str, af: str | None = None) -> Path:
    out = tmp_path / f"{name}.wav"
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for source in lavfi:
        cmd += ["-f", "lavfi", "-i", source]
    if len(lavfi) > 1:
        cmd += ["-filter_complex", f"{''.join(f'[{i}:a]' for i in range(len(lavfi)))}concat=n={len(lavfi)}:v=0:a=1"]
    if af:
        cmd += ["-af", af]
    subprocess.run([*cmd, str(out)], check=True, capture_output=True, timeout=60)
    return out


def _analyze(path: Path) -> dict:
    import asyncio

    return asyncio.run(analyze_track("ffmpeg", path))


@pytest.fixture(scope="module")
def synth(tmp_path_factory):
    if not HAS_FFMPEG:
        pytest.skip("ffmpeg not installed")
    root = tmp_path_factory.mktemp("synth")
    files = {
        "quiet_sine": _render(root, "quiet_sine", "sine=f=330:d=12:sample_rate=44100", af="volume=-20dB"),
        "noise": _render(root, "noise", "anoisesrc=d=12:c=white:a=0.3"),
        "clicks": _render(root, "clicks", f"aevalsrc='{CLICKS.format(bpm=128)}':d=16:s=44100"),
        # 1 s silence, 3 s quiet tone, 8 s loud clicks, 1.5 s silence.
        "intro": _render(
            root,
            "intro",
            "anullsrc=r=44100:cl=mono:d=1",
            "aevalsrc='0.02*sin(2*PI*330*t)':d=3:s=44100",
            f"aevalsrc='{CLICKS.format(bpm=120)}':d=8:s=44100",
            "anullsrc=r=44100:cl=mono:d=1.5",
        ),
        # Clicks fading in from very quiet to loud.
        "builds": _render(root, "builds", f"aevalsrc='(0.03+0.06*t)*sin(2*PI*90*t)*exp(-30*mod(t\\,0.5))':d=15:s=44100"),
    }
    return {name: (path, _analyze(path)) for name, path in files.items()}


# --- synthetic audio ----------------------------------------------------------------


@needs_ffmpeg
def test_quiet_sine_is_calm_without_a_tempo(synth):
    _, notes = synth["quiet_sine"]
    assert notes["version"] == ANALYSIS_VERSION
    assert notes["duration"] == pytest.approx(12, abs=0.1)
    assert notes["energy"] <= 2 and "calm" in notes["tags"]
    # A steady tone has no rhythm: the detector's artefact "beat" is discarded.
    assert notes["bpm"] is None and notes["beat_clarity"] == "weak"
    assert notes["brightness_hz"] == pytest.approx(330, rel=0.1)
    assert notes["loudness_lufs"] < -25
    assert notes["curve"] == "calm"


@needs_ffmpeg
def test_click_track_has_its_tempo_a_clear_beat_and_more_energy(synth):
    _, clicks = synth["clicks"]
    _, sine = synth["quiet_sine"]
    assert clicks["bpm"] == pytest.approx(128, abs=2)
    assert clicks["beat_clarity"] == "clear"
    assert clicks["energy"] >= 3 and clicks["energy"] > sine["energy"]
    assert "upbeat" in clicks["tags"]
    assert clicks["punch"] > 0.25 > sine["punch"]


@needs_ffmpeg
def test_noise_is_brighter_than_a_low_tone_and_has_no_clear_beat(synth):
    _, noise = synth["noise"]
    _, sine = synth["quiet_sine"]
    assert noise["brightness_hz"] > 3 * sine["brightness_hz"]
    assert noise["brightness"] == "bright"
    assert noise["beat_clarity"] != "clear"


@needs_ffmpeg
def test_silence_and_start_offset_skip_the_quiet_intro(synth):
    _, notes = synth["intro"]
    assert notes["lead_silence"] == pytest.approx(1.0, abs=0.05)
    # 1.5 s of digital silence plus the ~0.2 s decay of the last click below -50 dBFS.
    assert 1.5 <= notes["tail_silence"] <= 1.9
    # The loud part starts at 4 s; the offset lands on a beat within one period (0.5 s at 120 BPM).
    assert notes["start_offset"] == pytest.approx(4.0, abs=0.5)
    assert notes["usable_seconds"] == pytest.approx(13.5 - notes["start_offset"] - notes["tail_silence"], abs=0.05)


@needs_ffmpeg
def test_rising_track_builds_up(synth):
    _, notes = synth["builds"]
    assert notes["curve"] == "builds" and notes["curve_change_db"] >= 3


@needs_ffmpeg
def test_decoding_from_the_start_offset_reports_whole_track_times(synth):
    import asyncio

    path, _ = synth["intro"]
    analysis = asyncio.run(analyze_audio("ffmpeg", path, start=4.0))
    assert analysis is not None and analysis.content_start >= 4.0
    assert analysis.bpm == pytest.approx(120, abs=2) and analysis.first_beat >= 4.0


@needs_ffmpeg
def test_undecodable_file_raises(tmp_path):
    bad = tmp_path / "bad.mp3"
    bad.write_bytes(b"not really audio")
    with pytest.raises(RuntimeError):
        _analyze(bad)


# --- heuristics -----------------------------------------------------------------------


def test_brightness_of_a_pure_tone_is_its_frequency():
    rate = music_analysis.BRIGHTNESS_RATE
    for freq in (440, 1000, 3000):
        tone = array("h", (int(12000 * math.sin(2 * math.pi * freq * n / rate)) for n in range(rate)))
        assert brightness_hz(tone) == pytest.approx(freq, rel=0.02)
    assert brightness_hz(array("h", [0] * 100)) == 0.0


def test_energy_bins_and_curve_shape():
    assert [energy_level(s) for s in (0.0, 0.19, 0.2, 0.55, 0.8, 1.0)] == [1, 1, 2, 3, 5, 5]
    assert curve_shape([-30, -30, -28, -24, -20, -18])[0] == "builds"
    assert curve_shape([-12, -12, -15, -18, -20, -21])[0] == "fades"
    assert curve_shape([-14, -13, -14, -13, -14, -13])[0] == "steady"


def test_tag_rules():
    calm = derive_tags(energy=1, bpm=None, beat_confidence=0, punch=0.01, brightness=400, loudness_range=1, shape="calm", change_db=0)
    assert calm == ["calm"]
    hype = derive_tags(energy=5, bpm=128, beat_confidence=0.6, punch=0.3, brightness=2000, loudness_range=3, shape="steady", change_db=0)
    assert hype == ["energetic", "upbeat"]
    smooth = derive_tags(energy=3, bpm=80, beat_confidence=0.4, punch=0.08, brightness=1500, loudness_range=4, shape="steady", change_db=0)
    assert smooth == ["elegant"]
    epic = derive_tags(energy=3, bpm=90, beat_confidence=0.4, punch=0.2, brightness=1500, loudness_range=9, shape="builds", change_db=7)
    assert "dramatic" in epic
    assert derive_tags(energy=3, bpm=None, beat_confidence=0, punch=0.2, brightness=3200, loudness_range=2, shape="steady", change_db=0) == ["balanced"]


def test_start_snaps_to_the_nearest_beat_outside_the_leading_silence():
    beat = AudioAnalysis(duration=20, content_start=2.0, period=0.5, first_beat=2.1, confidence=0.5)
    assert snap_to_beat(2.0, beat, lead=0.0) == pytest.approx(2.1)
    assert snap_to_beat(1.7, beat, lead=0.0) == pytest.approx(1.6)
    assert snap_to_beat(1.7, beat, lead=1.65) == pytest.approx(2.1)
    assert snap_to_beat(1.7, None, lead=0.0) == 1.7


def test_arabic_description():
    assert describe_ar({"tags": ["calm", "elegant", "upbeat"], "bpm": 96.4}) == "هادئة، راقية • 96 BPM"
    assert describe_ar({"tags": ["energetic"], "bpm": None}) == "حماسية"
    assert describe_ar(None) == ""


# --- start offset in the render -------------------------------------------------------


def test_render_starts_the_music_at_the_analysed_offset():
    track = SimpleNamespace(analysis={"version": ANALYSIS_VERSION, "start_offset": 4.0})
    assert music_start(track) == 4.0
    assert music_start(SimpleNamespace(analysis=None)) == 0.0
    assert music_start(SimpleNamespace(analysis={"version": 0, "start_offset": 9})) == 0.0

    # The beat grid of an excerpt decoded from 4 s, expressed in whole-track time.
    audio = shifted(AudioAnalysis(duration=20, content_start=0.0, period=0.5, first_beat=0.1, confidence=0.5), 4.0)
    options = RenderOptions()
    timeline = plan_timeline(3, options, audio=audio, seed=1)
    td = timeline.transition_duration
    assert timeline.audio_offset >= 4.0 - td
    # The first transition still ends on a beat of the track.
    assert ((timeline.audio_offset + td - 4.1) / 0.5) == pytest.approx(round((timeline.audio_offset + td - 4.1) / 0.5), abs=1e-6)
    cmd = build_render_command(ffmpeg="ffmpeg", frames=[Path(f"/tmp/f{i}.jpg") for i in range(3)], output=Path("/tmp/o.mp4"), options=options, audio=Path("/tmp/s.mp3"), timeline=timeline)
    assert f"atrim=start={timeline.audio_offset:.3f}" in cmd[cmd.index("-filter_complex") + 1]

    without_sync = plan_timeline(3, options, audio=audio, beat_sync=False, smart_motion=False)
    assert without_sync.audio_offset == pytest.approx(4.0)
