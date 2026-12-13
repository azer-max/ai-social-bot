"""Exact text branding drawn onto processed photos.

AI image models misspell Arabic and digits, so brand name, season and phone
numbers are rendered here with real fonts instead of being requested in a prompt.
CPU-bound; call through asyncio.to_thread from async code.
"""

import io
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

FONTS_DIR = Path(__file__).resolve().parents[3] / "assets" / "fonts"
TITLE_FONT = FONTS_DIR / "ArefRuqaa-Bold.ttf"
TEXT_FONT = FONTS_DIR / "Tajawal-Medium.ttf"

TEXT_COLOR = (24, 20, 17, 255)
BAND_COLOR = (247, 241, 232)
BAND_ALPHA = 95
GLOW_STRENGTH = 1.6
# Ken Burns zoom crops up to ~6% of the frame edges; keep text clear of that.
BOTTOM_MARGIN = 0.075
MAX_TEXT_WIDTH = 0.86


@dataclass(frozen=True)
class Branding:
    title: str = ""
    subtitle: str = ""
    footer: str = ""

    @property
    def lines(self) -> list[tuple[str, Path, float]]:
        """(text, font, size relative to the layout basis) for each non-empty line."""

        spec = [(self.title, TITLE_FONT, 0.105), (self.subtitle, TEXT_FONT, 0.05), (self.footer, TEXT_FONT, 0.04)]
        return [(text.strip(), font, size) for text, font, size in spec if text and text.strip()]

    @property
    def is_empty(self) -> bool:
        return not self.lines


@lru_cache(maxsize=64)
def _font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    if not features.check("raqm"):
        raise RuntimeError("Pillow was built without libraqm; Arabic text cannot be shaped")
    return ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.RAQM)


def fitted_font(text: str, path: Path, size: int, max_width: int) -> tuple[ImageFont.FreeTypeFont, tuple[int, int, int, int]]:
    while True:
        font = _font(path, size)
        box = font.getbbox(text)
        if box[2] - box[0] <= max_width or size <= 10:
            return font, box
        size = max(10, int(size * 0.92))


def apply_branding(data: bytes, branding: Branding, *, quality: int = 93) -> bytes:
    with Image.open(io.BytesIO(data)) as source:
        img = source.convert("RGBA")
    width, height = img.size
    basis = min(width, height * 0.75)
    max_width = int(width * MAX_TEXT_WIDTH)

    rendered = []
    for text, path, ratio in branding.lines:
        font, box = fitted_font(text, path, max(10, int(basis * ratio)), max_width)
        rendered.append((text, font, box))

    gap = int(basis * 0.018)
    block_height = sum(box[3] - box[1] for _, _, box in rendered) + gap * (len(rendered) - 1)
    bottom = int(height * (1 - BOTTOM_MARGIN))
    top = bottom - block_height

    # A faint band plus a glow hugging the letters keeps text legible without
    # washing out the clothing underneath.
    band_top = max(0, top - int(basis * 0.08))
    band = Image.new("RGBA", (width, height - band_top), BAND_COLOR + (0,))
    band_height = band.height
    fade = max(1, top - band_top)
    alpha = Image.new("L", (1, band_height))
    for y in range(band_height):
        alpha.putpixel((0, y), int(BAND_ALPHA * min(1.0, y / fade)))
    band.putalpha(alpha.resize((width, band_height)))
    img.alpha_composite(band, (0, band_top))

    mask = Image.new("L", img.size, 0)
    mask_draw = ImageDraw.Draw(mask)
    positions = []
    y = top
    for text, font, box in rendered:
        position = ((width - (box[2] - box[0])) / 2 - box[0], y - box[1])
        positions.append((position, text, font))
        mask_draw.text(position, text, font=font, fill=255)
        y += box[3] - box[1] + gap

    spread = max(3, int(basis * 0.012)) | 1
    glow_alpha = mask.filter(ImageFilter.MaxFilter(spread)).filter(ImageFilter.GaussianBlur(basis * 0.014))
    glow_alpha = glow_alpha.point(lambda v: min(255, int(v * GLOW_STRENGTH)))
    glow = Image.new("RGBA", img.size, BAND_COLOR + (0,))
    glow.putalpha(glow_alpha)
    img.alpha_composite(glow)

    draw = ImageDraw.Draw(img)
    for position, text, font in positions:
        draw.text(position, text, font=font, fill=TEXT_COLOR)

    out = io.BytesIO()
    img.convert("RGB").save(out, format="JPEG", quality=quality)
    return out.getvalue()
