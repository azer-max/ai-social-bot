"""Pillow helpers. CPU-bound; call through asyncio.to_thread from async code."""

import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp", "MPO": "image/jpeg"}
MIN_SIDE = 200


class InvalidImageError(ValueError):
    pass


@dataclass
class ImageInfo:
    width: int
    height: int
    mime_type: str


def validate_image(data: bytes, max_bytes: int) -> ImageInfo:
    if not data:
        raise InvalidImageError("Image file is empty")
    if len(data) > max_bytes:
        raise InvalidImageError(f"Image is {len(data) // 1024 // 1024}MB; limit is {max_bytes // 1024 // 1024}MB")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format or ""
            width, height = img.size
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise InvalidImageError(f"Not a valid image: {exc}") from exc
    if fmt not in ALLOWED_FORMATS:
        raise InvalidImageError(f"Unsupported image format: {fmt or 'unknown'}")
    if min(width, height) < MIN_SIDE:
        raise InvalidImageError(f"Image too small ({width}x{height}); minimum side is {MIN_SIDE}px")
    return ImageInfo(width=width, height=height, mime_type=ALLOWED_FORMATS[fmt])


def _open_rgb(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def to_jpeg(data: bytes, *, max_side: int | None = None, quality: int = 90) -> tuple[bytes, int, int]:
    img = _open_rgb(data)
    if max_side and max(img.size) > max_side:
        img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=quality, optimize=True)
    return out.getvalue(), img.width, img.height


def make_thumbnail(data: bytes, size: int = 480) -> bytes:
    thumb, _, _ = to_jpeg(data, max_side=size, quality=82)
    return thumb


def local_enhance(data: bytes) -> bytes:
    """Deterministic, offline enhancement: auto-contrast, color, sharpness."""

    img = _open_rgb(data)
    img = ImageOps.autocontrast(img, cutoff=0.5)
    img = ImageEnhance.Color(img).enhance(1.12)
    img = ImageEnhance.Contrast(img).enhance(1.05)
    img = img.filter(ImageFilter.UnsharpMask(radius=1.6, percent=70, threshold=3))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=93)
    return out.getvalue()


def prepare_video_frame(source: Path, target: Path, width: int, height: int, overscan: float = 1.0) -> None:
    """Fit the photo inside a WxH canvas over a blurred cover background (no cropping of the subject)."""

    out_w, out_h = int(width * overscan), int(height * overscan)
    img = ImageOps.exif_transpose(Image.open(source)).convert("RGB")
    background = ImageOps.fit(img, (out_w, out_h), Image.Resampling.LANCZOS)
    background = background.filter(ImageFilter.GaussianBlur(radius=max(out_w, out_h) // 40))
    background = ImageEnhance.Brightness(background).enhance(0.6)

    target_ratio = out_w / out_h
    ratio = img.width / img.height
    if abs(ratio - target_ratio) < 0.04:
        foreground = ImageOps.fit(img, (out_w, out_h), Image.Resampling.LANCZOS)
        background.paste(foreground, (0, 0))
    else:
        foreground = img.copy()
        foreground.thumbnail((out_w, out_h), Image.Resampling.LANCZOS)
        if foreground.width < out_w and foreground.height < out_h:
            scale = min(out_w / foreground.width, out_h / foreground.height)
            foreground = img.resize((int(img.width * scale), int(img.height * scale)), Image.Resampling.LANCZOS)
        background.paste(foreground, ((out_w - foreground.width) // 2, (out_h - foreground.height) // 2))
    target.parent.mkdir(parents=True, exist_ok=True)
    background.save(target, format="JPEG", quality=92)
