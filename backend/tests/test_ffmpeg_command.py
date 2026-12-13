import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.services.video.command_builder import (
    RenderOptions,
    build_render_command,
    build_thumbnail_command,
    effective_transition,
    total_duration,
)

FRAMES = [Path(f"/tmp/frame_{i}.jpg") for i in range(3)]


def _filter(cmd: list[str]) -> str:
    return cmd[cmd.index("-filter_complex") + 1]


def test_requires_frames():
    with pytest.raises(ValueError):
        build_render_command(ffmpeg="ffmpeg", frames=[], output=Path("/tmp/out.mp4"), options=RenderOptions(), audio=None)


def test_default_output_is_vertical_h264_aac():
    cmd = build_render_command(ffmpeg="ffmpeg", frames=FRAMES, output=Path("/tmp/out.mp4"), options=RenderOptions(), audio=None)

    assert cmd[0] == "ffmpeg"
    assert cmd[-1] == "/tmp/out.mp4"
    for flag, value in [("-c:v", "libx264"), ("-c:a", "aac"), ("-pix_fmt", "yuv420p"), ("-movflags", "+faststart"), ("-r", "30")]:
        assert cmd[cmd.index(flag) + 1] == value
    graph = _filter(cmd)
    assert "1080" in graph and "1920" in graph
    assert graph.count("zoompan") == 3


def test_silent_track_when_no_music():
    cmd = build_render_command(ffmpeg="ffmpeg", frames=FRAMES, output=Path("/tmp/out.mp4"), options=RenderOptions(), audio=None)
    assert "anullsrc" in " ".join(cmd)
    assert "-stream_loop" not in cmd
    assert cmd.count("-i") == len(FRAMES) + 1


def test_music_is_looped_and_trimmed():
    options = RenderOptions()
    cmd = build_render_command(ffmpeg="ffmpeg", frames=FRAMES, output=Path("/tmp/out.mp4"), options=options, audio=Path("/tmp/song.mp3"))
    assert "-stream_loop" in cmd
    assert "/tmp/song.mp3" in cmd
    assert "anullsrc" not in " ".join(cmd)
    # Cuts are rounded to whole frames.
    assert float(cmd[cmd.index("-t") + 1]) == pytest.approx(total_duration(options, len(FRAMES)), abs=1.5 / options.fps)


def test_crossfade_offsets_follow_image_duration():
    options = RenderOptions(image_duration=1.5, transition="fade", transition_duration=0.4)
    graph = _filter(build_render_command(ffmpeg="ffmpeg", frames=FRAMES, output=Path("/tmp/o.mp4"), options=options, audio=None))
    assert graph.count("xfade") == 2
    assert "transition=fade" in graph
    assert "offset=1.5" in graph
    assert "offset=3" in graph


def test_no_transition_uses_concat():
    options = RenderOptions(transition="none")
    graph = _filter(build_render_command(ffmpeg="ffmpeg", frames=FRAMES, output=Path("/tmp/o.mp4"), options=options, audio=None))
    assert "xfade" not in graph
    assert "concat=n=3" in graph


def test_durations():
    options = RenderOptions(image_duration=1.35, transition_duration=0.35)
    assert effective_transition(options, 1) == 0
    assert effective_transition(RenderOptions(transition="none"), 5) == 0
    assert effective_transition(options, 5) == 0.35
    assert effective_transition(RenderOptions(image_duration=0.5, transition_duration=1.0), 3) == pytest.approx(0.3)
    assert total_duration(options, 20) == round(20 * 1.35 + 0.35, 3)


def test_thumbnail_command():
    cmd = build_thumbnail_command(ffmpeg="ffmpeg", video=Path("/tmp/v.mp4"), output=Path("/tmp/t.jpg"))
    assert "/tmp/v.mp4" in cmd and cmd[-1] == "/tmp/t.jpg"
    assert "-frames:v" in cmd


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg not installed")
def test_real_render_produces_playable_video(tmp_path):
    from PIL import Image

    frames = []
    for i, color in enumerate(["red", "green", "blue"]):
        path = tmp_path / f"frame_{i}.jpg"
        Image.new("RGB", (360, 640), color).save(path)
        frames.append(path)
    output = tmp_path / "out.mp4"
    options = RenderOptions(width=360, height=640, fps=24, image_duration=0.6, transition_duration=0.2, preset="ultrafast")
    cmd = build_render_command(ffmpeg="ffmpeg", frames=frames, output=output, options=options, audio=None)
    subprocess.run(cmd, check=True, capture_output=True, timeout=120)

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height", "-show_entries", "format=duration", "-of", "json", str(output)],
        check=True,
        capture_output=True,
        text=True,
    )
    info = json.loads(probe.stdout)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert (video["codec_name"], video["width"], video["height"]) == ("h264", 360, 640)
    assert audio["codec_name"] == "aac"
    assert float(info["format"]["duration"]) == pytest.approx(total_duration(options, 3), abs=0.15)
