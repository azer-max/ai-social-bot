"""Cheap per-photo heuristics for the renderer: a quality score (to pick the hero shot) and a focal point.

CPU-bound Pillow work on small downscaled copies; call through asyncio.to_thread.
"""

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps, ImageStat

ANALYSIS_SIDE = 256
FOCAL_SIZE = (54, 96)


@dataclass(frozen=True)
class FrameInfo:
    path: Path
    score: float
    # Relative (x, y) of the busiest region of the prepared 9:16 frame; 0.5/0.5 is the centre.
    focal: tuple[float, float] = (0.5, 0.5)


def quality_score(source: Path) -> float:
    """Higher for sharp, well-exposed, contrasty photos."""

    with Image.open(source) as img:
        gray = ImageOps.exif_transpose(img).convert("L")
    gray.thumbnail((ANALYSIS_SIDE, ANALYSIS_SIDE))
    sharpness = ImageStat.Stat(gray.filter(ImageFilter.FIND_EDGES)).mean[0]
    stat = ImageStat.Stat(gray)
    brightness, contrast = stat.mean[0], stat.stddev[0]
    exposure = max(0.0, 1.0 - abs(brightness - 125.0) / 125.0)
    return round(sharpness * (0.4 + 0.6 * exposure) * (0.5 + min(contrast, 80.0) / 160.0), 4)


def focal_point(frame: Path) -> tuple[float, float]:
    """Edge-weighted centroid; the blurred letterbox background contributes almost nothing."""

    with Image.open(frame) as img:
        small = img.convert("L").resize(FOCAL_SIZE)
    edges = small.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.BoxBlur(2))
    width, height = edges.size
    pixels = edges.load()
    total = sx = sy = 0.0
    for y in range(1, height - 1):
        for x in range(1, width - 1):
            weight = float(pixels[x, y]) ** 2
            total += weight
            sx += weight * x
            sy += weight * y
    if total <= 0:
        return (0.5, 0.5)
    return (round(sx / total / (width - 1), 3), round(sy / total / (height - 1), 3))


def analyze_frame(source: Path, frame: Path) -> FrameInfo:
    return FrameInfo(path=frame, score=quality_score(source), focal=focal_point(frame))


def hero_first(frames: list[FrameInfo]) -> list[FrameInfo]:
    """Move the best-scoring photo to the front; the rest keep the user's order."""

    if len(frames) < 2:
        return list(frames)
    hero = max(range(len(frames)), key=lambda i: frames[i].score)
    return [frames[hero], *frames[:hero], *frames[hero + 1 :]]
