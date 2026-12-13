"""Closing card: the hero photo blurred and darkened, with the branding lines centred in exact fonts.

CPU-bound; call through asyncio.to_thread.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from app.services.image.branding import TEXT_FONT, TITLE_FONT, Branding, fitted_font

TEXT_COLOR = (250, 246, 238)
SHADOW_COLOR = (0, 0, 0, 150)


def make_end_card(background: Path, target: Path, width: int, height: int, branding: Branding) -> None:
    with Image.open(background) as img:
        base = img.convert("RGB").resize((width, height))
    base = base.filter(ImageFilter.GaussianBlur(radius=max(width, height) // 30))
    base = ImageEnhance.Brightness(base).enhance(0.42).convert("RGBA")

    max_width = int(width * 0.86)
    spec = [(branding.title, TITLE_FONT, 0.12), (branding.subtitle, TEXT_FONT, 0.06), (branding.footer, TEXT_FONT, 0.058)]
    rendered = []
    for text, path, ratio in spec:
        if not text or not text.strip():
            continue
        font, box = fitted_font(text.strip(), path, max(10, int(width * ratio)), max_width)
        rendered.append((text.strip(), font, box))
    gap = int(width * 0.04)
    block = sum(box[3] - box[1] for _, _, box in rendered) + gap * (len(rendered) - 1)

    shadow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    positions = []
    y = (height - block) / 2
    for text, font, box in rendered:
        position = ((width - (box[2] - box[0])) / 2 - box[0], y - box[1])
        positions.append((position, text, font))
        shadow_draw.text((position[0] + 3, position[1] + 4), text, font=font, fill=SHADOW_COLOR)
        y += box[3] - box[1] + gap
    base.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(6)))

    draw = ImageDraw.Draw(base)
    if len(rendered) > 1:
        first_bottom = positions[0][0][1] + rendered[0][2][3] + gap / 2
        draw.line([(width * 0.38, first_bottom), (width * 0.62, first_bottom)], fill=TEXT_COLOR + (170,), width=max(2, width // 400))
    for position, text, font in positions:
        draw.text(position, text, font=font, fill=TEXT_COLOR)

    target.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(target, format="JPEG", quality=92)
