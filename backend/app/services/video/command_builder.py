"""Pure FFmpeg command construction for 9:16 slideshow videos (unit-testable).

Each prepared frame is animated with zoompan (Ken Burns zoom / pan) following a Timeline,
clips are chained with xfade transitions, and music is offset, looped/trimmed and faded.
"""

from pathlib import Path

from app.services.video.timeline import (
    MOTIONS,
    Clip,
    RenderOptions,
    Timeline,
    classic_timeline,
    effective_transition,
    frames_for,
    total_duration,
)

__all__ = [
    "MOTIONS",
    "RenderOptions",
    "Timeline",
    "build_render_command",
    "build_thumbnail_command",
    "effective_transition",
    "total_duration",
    "zoompan_filter",
]

# Horizontal / vertical travel of a pan, as a fraction of the room the zoom leaves.
PAN_RANGE = (0.1, 0.9)


def _progress(frames: int, eased: bool, ease_out: bool = False) -> str:
    p = f"(on/{max(frames - 1, 1)})"
    if ease_out:
        return f"(1-(1-{p})*(1-{p}))"
    return f"({p}*{p}*(3-2*{p}))" if eased else p


def zoompan_filter(index: int, clip: Clip, options: RenderOptions, frames: int) -> str:
    z = max(0.0, options.zoom_intensity if clip.zoom is None else clip.zoom)
    w, h = options.width, options.height
    e = _progress(frames, clip.eased)
    fx, fy = clip.focal
    anchor_x, anchor_y = f"(iw-iw/zoom)*{fx:.3f}", f"(ih-ih/zoom)*{fy:.3f}"
    lo, hi = PAN_RANGE if clip.eased else (0.0, 1.0)
    forward, backward = f"({lo}+{hi - lo:.2f}*{e})", f"({hi}-{hi - lo:.2f}*{e})"
    motion = clip.motion
    if motion in ("zoom_in", "zoom_in_center"):
        zoom, x, y = f"1+{z:.4f}*{e}", anchor_x, anchor_y
    elif motion == "zoom_out":
        zoom, x, y = f"1+{z:.4f}*(1-{e})", anchor_x, anchor_y
    elif motion == "reveal":
        # Opening punch: starts close on the subject and settles quickly (ease-out).
        zoom, x, y = f"1+{z * 1.4:.4f}*(1-{_progress(frames, True, ease_out=True)})", anchor_x, anchor_y
    elif motion == "pan_right":
        zoom, x, y = f"{1 + z:.4f}", f"(iw-iw/zoom)*{forward}", anchor_y
    elif motion == "pan_left":
        zoom, x, y = f"{1 + z:.4f}", f"(iw-iw/zoom)*{backward}", anchor_y
    elif motion == "pan_down":
        zoom, x, y = f"{1 + z:.4f}", anchor_x, f"(ih-ih/zoom)*{forward}"
    else:  # pan_up
        zoom, x, y = f"{1 + z:.4f}", anchor_x, f"(ih-ih/zoom)*{backward}"
    return (
        f"[{index}:v]scale={w * 2}:{h * 2},"
        f"zoompan=z='{zoom}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={options.fps},"
        f"setsar=1,format=yuv420p[v{index}]"
    )


def build_render_command(
    *,
    ffmpeg: str,
    frames: list[Path],
    output: Path,
    options: RenderOptions,
    audio: Path | None,
    timeline: Timeline | None = None,
) -> list[str]:
    if not frames:
        raise ValueError("At least one frame is required to render a video")
    timeline = timeline or classic_timeline(len(frames), options)
    if len(timeline.clips) != len(frames):
        raise ValueError(f"Timeline has {len(timeline.clips)} clips for {len(frames)} frames")

    count = len(frames)
    fps = options.fps
    td_frames = frames_for(timeline.transition_duration, fps) if timeline.transition_duration > 0 and count > 1 else 0
    # Cut points are rounded cumulatively so beat-aligned cuts never drift by accumulated rounding.
    starts, elapsed = [], 0.0
    for clip in timeline.clips:
        starts.append(frames_for(elapsed, fps) if elapsed else 0)
        elapsed += clip.duration
    ends = starts[1:] + [frames_for(elapsed, fps)]
    total_frames = ends[-1] + td_frames
    duration = total_frames / fps

    args: list[str] = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    for frame in frames:
        args += ["-i", str(frame)]
    audio_index = count
    if audio is not None:
        args += ["-stream_loop", "-1", "-i", str(audio)]
    else:
        args += ["-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]

    filters = [
        zoompan_filter(i, clip, options, max(1, ends[i] - starts[i] + td_frames))
        for i, clip in enumerate(timeline.clips)
    ]

    if count == 1:
        last = "v0"
    elif td_frames == 0:
        filters.append("".join(f"[v{i}]" for i in range(count)) + f"concat=n={count}:v=1:a=0[vcat]")
        last = "vcat"
    else:
        last = "v0"
        td = td_frames / fps
        for i in range(1, count):
            label = f"x{i}"
            transition = timeline.clips[i - 1].transition
            if transition in ("none", "mixed"):
                transition = "fade"
            filters.append(
                f"[{last}][v{i}]xfade=transition={transition}:duration={td:.3f}:offset={starts[i] / fps:.3f}[{label}]"
            )
            last = label
    filters.append(f"[{last}]trim=duration={duration:.3f},setpts=PTS-STARTPTS,format=yuv420p[vout]")

    offset = timeline.audio_offset if audio is not None else 0.0
    fade_out = min(1.5, max(0.5, duration * 0.2))
    fade_start = max(0.0, duration - fade_out)
    filters.append(
        f"[{audio_index}:a]atrim=start={offset:.3f}:duration={duration:.3f},asetpts=PTS-STARTPTS,"
        f"afade=t=in:st=0:d=0.15,afade=t=out:st={fade_start:.3f}:d={fade_out:.3f}[aout]"
    )

    args += [
        "-filter_complex", ";".join(filters),
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", options.preset,
        "-crf", str(options.crf),
        "-profile:v", "high",
        "-pix_fmt", "yuv420p",
        "-r", str(fps),
        "-c:a", "aac",
        "-b:a", options.audio_bitrate,
        "-ar", "44100",
        "-movflags", "+faststart",
        "-t", f"{duration:.3f}",
        str(output),
    ]
    return args


def build_thumbnail_command(*, ffmpeg: str, video: Path, output: Path, at_seconds: float = 0.5, width: int = 540) -> list[str]:
    return [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{at_seconds:.2f}", "-i", str(video),
        "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "3",
        str(output),
    ]
