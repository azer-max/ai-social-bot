"""Smarter renders: timeline planning, beat detection, hero ordering and the FFmpeg graph built from them."""

import json
import math
import re
import shutil
import subprocess
from array import array
from pathlib import Path

import pytest

from app.services.video.beats import RATE, AudioAnalysis, analyze_samples
from app.services.video.command_builder import build_render_command
from app.services.video.frame_analysis import FrameInfo, focal_point, hero_first, quality_score
from app.services.video.timeline import MIXED_TRANSITIONS, RenderOptions, plan_timeline

FRAMES = [Path(f"/tmp/frame_{i}.jpg") for i in range(6)]
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _graph(cmd: list[str]) -> str:
    return cmd[cmd.index("-filter_complex") + 1]


def _offsets(graph: str) -> list[float]:
    return [float(x) for x in re.findall(r"offset=([\d.]+)", graph)]


def _click_track(bpm: float, seconds: float, first: float = 0.25) -> array:
    samples = array("h", [0] * int(RATE * seconds))
    period = 60.0 / bpm
    t = first
    while t < seconds:
        start = int(t * RATE)
        for i in range(min(400, len(samples) - start)):
            samples[start + i] = int(20000 * math.sin(i / 3.0) * (1 - i / 400))
        t += period
    return samples


# --- beats ------------------------------------------------------------------------


def test_detects_tempo_and_phase_of_a_click_track():
    analysis = analyze_samples(_click_track(120, 20, first=0.25))
    assert analysis is not None and analysis.period is not None
    assert analysis.bpm == pytest.approx(120, abs=2)
    beat = analysis.beat_at_or_after(1.0)
    assert (beat - 0.25) / analysis.period == pytest.approx(round((beat - 0.25) / analysis.period), abs=0.1)


def test_silence_or_noise_has_no_beat_grid():
    assert analyze_samples(array("h", [0] * RATE * 5)) is None
    import random

    rng = random.Random(4)
    noise = array("h", [rng.randint(-3000, 3000) for _ in range(RATE * 6)])
    result = analyze_samples(noise)
    assert result is None or result.period is None


def test_leading_silence_is_skipped():
    track = array("h", [0] * RATE * 2) + _click_track(100, 10)
    assert analyze_samples(track).content_start == pytest.approx(2.25, abs=0.05)


# --- timeline ---------------------------------------------------------------------


def test_smart_plan_varies_motion_and_opens_with_a_reveal():
    timeline = plan_timeline(6, RenderOptions(transition="mixed"), seed=7)
    motions = [c.motion for c in timeline.clips]
    assert motions[0] == "reveal"
    assert all(a != b for a, b in zip(motions, motions[1:]))
    assert len(set(motions)) >= 3
    transitions = [c.transition for c in timeline.clips[:-1]]
    assert set(transitions) <= set(MIXED_TRANSITIONS)
    assert all(a != b for a, b in zip(transitions, transitions[1:]))
    assert timeline.clips[0].duration > timeline.clips[1].duration


def test_beat_sync_snaps_durations_and_lands_transitions_on_beats():
    audio = AudioAnalysis(duration=30, content_start=0.4, period=0.5, first_beat=0.1, confidence=0.4)
    options = RenderOptions(image_duration=1.35, transition_duration=0.35, transition="fade")
    timeline = plan_timeline(5, options, audio=audio, seed=1)

    assert timeline.bpm == 120
    for clip in timeline.clips:
        assert (clip.duration / 0.5) == pytest.approx(round(clip.duration / 0.5))
    start = 0.0
    for clip in timeline.clips[:-1]:
        start += clip.duration
        audio_time = start + timeline.transition_duration + timeline.audio_offset
        assert ((audio_time - 0.1) / 0.5) == pytest.approx(round((audio_time - 0.1) / 0.5), abs=1e-6)
    assert timeline.audio_offset + timeline.transition_duration >= 0.35


def test_beat_sync_off_keeps_configured_duration():
    audio = AudioAnalysis(duration=30, content_start=0.0, period=0.5, first_beat=0.0, confidence=0.4)
    timeline = plan_timeline(4, RenderOptions(image_duration=1.35), audio=audio, beat_sync=False, seed=1)
    assert timeline.bpm is None
    assert [c.duration for c in timeline.clips[1:]] == [1.35, 1.35, 1.35]


def test_text_safe_plan_avoids_vertical_pans_and_keeps_focus_low():
    focal = [(0.5, 0.2)] * 12
    timeline = plan_timeline(12, RenderOptions(), focal_points=focal, text_safe=True, seed=3)
    assert not {"pan_up", "pan_down"} & {c.motion for c in timeline.clips}
    assert all(c.focal[1] >= 0.5 for c in timeline.clips)


def test_end_card_is_the_last_clip_and_fades_in():
    timeline = plan_timeline(3, RenderOptions(transition="mixed"), end_card=True, seed=2)
    assert len(timeline.clips) == 4
    assert timeline.clips[-2].transition == "fade"
    assert timeline.clips[-1].duration >= 2.0


def test_classic_plan_when_everything_smart_is_off():
    timeline = plan_timeline(3, RenderOptions(transition="slideleft"), smart_motion=False, beat_sync=False)
    assert [c.motion for c in timeline.clips] == ["zoom_in", "pan_right", "zoom_out"]
    assert {c.transition for c in timeline.clips} == {"slideleft"}


# --- filter graph -----------------------------------------------------------------


def test_graph_uses_per_cut_transitions_and_frame_exact_offsets():
    options = RenderOptions(fps=30, transition="mixed")
    timeline = plan_timeline(6, options, seed=5)
    graph = _graph(build_render_command(ffmpeg="ffmpeg", frames=FRAMES, output=Path("/tmp/o.mp4"), options=options, audio=None, timeline=timeline))

    used = re.findall(r"xfade=transition=(\w+)", graph)
    assert used == [c.transition for c in timeline.clips[:-1]]
    offsets = _offsets(graph)
    assert offsets == sorted(offsets)
    assert all(abs(o * 30 - round(o * 30)) < 0.02 for o in offsets)  # printed with 3 decimals
    assert graph.count("zoompan") == 6
    assert "*(3-2*" in graph  # eased motion


def test_graph_trims_music_from_the_beat_offset():
    audio = AudioAnalysis(duration=30, content_start=0.3, period=0.5, first_beat=0.05, confidence=0.4)
    options = RenderOptions()
    timeline = plan_timeline(3, options, audio=audio, seed=1)
    cmd = build_render_command(ffmpeg="ffmpeg", frames=FRAMES[:3], output=Path("/tmp/o.mp4"), options=options, audio=Path("/tmp/s.mp3"), timeline=timeline)
    graph = _graph(cmd)
    assert f"atrim=start={timeline.audio_offset:.3f}" in graph
    assert "afade=t=out" in graph
    assert float(cmd[cmd.index("-t") + 1]) == pytest.approx(timeline.total, abs=1.5 / options.fps)


def test_timeline_must_match_frames():
    timeline = plan_timeline(2, RenderOptions(), seed=1)
    with pytest.raises(ValueError):
        build_render_command(ffmpeg="ffmpeg", frames=FRAMES[:3], output=Path("/tmp/o.mp4"), options=RenderOptions(), audio=None, timeline=timeline)


# --- frame analysis ---------------------------------------------------------------


def test_hero_first_moves_only_the_best_photo():
    infos = [FrameInfo(Path(f"/f{i}"), score) for i, score in enumerate([1.0, 3.0, 2.0, 0.5])]
    assert [i.path.name for i in hero_first(infos)] == ["f1", "f0", "f2", "f3"]


def test_sharp_photo_scores_higher_and_focal_follows_detail(tmp_path):
    from PIL import Image, ImageDraw, ImageFilter

    sharp = Image.new("RGB", (540, 960), (120, 120, 120))
    draw = ImageDraw.Draw(sharp)
    for x in range(330, 520, 12):
        draw.line([(x, 100), (x, 500)], fill=(250, 250, 250), width=4)
    sharp.save(tmp_path / "sharp.jpg")
    sharp.filter(ImageFilter.GaussianBlur(12)).save(tmp_path / "blurry.jpg")

    assert quality_score(tmp_path / "sharp.jpg") > quality_score(tmp_path / "blurry.jpg")
    fx, fy = focal_point(tmp_path / "sharp.jpg")
    assert fx > 0.6 and fy < 0.5


# --- real render ------------------------------------------------------------------


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_real_smart_render_with_end_card(tmp_path):
    from PIL import Image

    from app.services.image.branding import Branding
    from app.services.video.end_card import make_end_card

    frames = []
    for i, color in enumerate(["red", "green", "blue"]):
        path = tmp_path / f"frame_{i}.jpg"
        Image.new("RGB", (360, 640), color).save(path)
        frames.append(path)
    card = tmp_path / "card.jpg"
    make_end_card(frames[0], card, 360, 640, Branding("مكتب نسر البرية", "شتاء 2026", "01033933544"))
    frames.append(card)

    options = RenderOptions(width=360, height=640, fps=24, image_duration=0.6, transition_duration=0.2, preset="ultrafast", transition="mixed")
    timeline = plan_timeline(3, options, end_card=True, seed=4)
    output = tmp_path / "out.mp4"
    subprocess.run(build_render_command(ffmpeg="ffmpeg", frames=frames, output=output, options=options, audio=None, timeline=timeline), check=True, capture_output=True, timeout=120)

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height", "-show_entries", "format=duration", "-of", "json", str(output)],
        check=True, capture_output=True, text=True,
    )
    info = json.loads(probe.stdout)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert (video["codec_name"], video["width"], video["height"]) == ("h264", 360, 640)
    assert float(info["format"]["duration"]) == pytest.approx(timeline.total, abs=0.15)
