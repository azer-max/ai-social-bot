"""Thin async wrappers around ffmpeg / ffprobe subprocesses."""

import asyncio
import json
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class FFmpegError(RuntimeError):
    def __init__(self, message: str, *, stderr: str = "", command: str = "") -> None:
        super().__init__(message)
        self.stderr = stderr
        self.command = command


@dataclass
class ProbeResult:
    width: int | None
    height: int | None
    duration: float | None
    fps: float | None
    codec: str | None
    audio_codec: str | None
    size: int


def command_to_string(args: list[str]) -> str:
    return " ".join(shlex.quote(arg) for arg in args)


async def run_command(args: list[str], *, timeout: float) -> tuple[str, str]:
    process = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        process.kill()
        await process.wait()
        raise FFmpegError(f"{Path(args[0]).name} timed out after {timeout:.0f}s", command=command_to_string(args))
    out, err = stdout.decode("utf-8", "replace"), stderr.decode("utf-8", "replace")
    if process.returncode != 0:
        tail = "\n".join(err.strip().splitlines()[-15:])
        raise FFmpegError(
            f"{Path(args[0]).name} exited with code {process.returncode}: {tail[-600:]}",
            stderr=err[-20000:],
            command=command_to_string(args),
        )
    return out, err


def _parse_fps(value: str | None) -> float | None:
    if not value or value == "0/0":
        return None
    if "/" in value:
        num, den = value.split("/", 1)
        return round(float(num) / float(den), 3) if float(den) else None
    return float(value)


def parse_probe(data: dict[str, Any], size: int) -> ProbeResult:
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
    duration = data.get("format", {}).get("duration") or video.get("duration")
    return ProbeResult(
        width=video.get("width"),
        height=video.get("height"),
        duration=round(float(duration), 3) if duration else None,
        fps=_parse_fps(video.get("avg_frame_rate") or video.get("r_frame_rate")),
        codec=video.get("codec_name"),
        audio_codec=audio.get("codec_name"),
        size=size,
    )


async def probe(ffprobe: str, path: Path, timeout: float = 60) -> ProbeResult:
    out, _ = await run_command(
        [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        timeout=timeout,
    )
    return parse_probe(json.loads(out or "{}"), path.stat().st_size)


async def ffmpeg_version(ffmpeg: str) -> str | None:
    try:
        out, _ = await run_command([ffmpeg, "-version"], timeout=10)
    except (FFmpegError, FileNotFoundError, OSError):
        return None
    return out.splitlines()[0] if out else None
