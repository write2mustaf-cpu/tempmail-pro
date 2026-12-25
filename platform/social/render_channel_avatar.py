"""Render the NOVA FORGE channel avatar (engineering + app studio)."""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

S = 2
SIZE = 1024
W = SIZE * S
OUT = Path(__file__).resolve().parent / "nova-forge-1024.png"
FONT_BOLD = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"
WHITE = (245, 248, 255, 255)
MUTED = (148, 163, 184, 255)
CYAN = (34, 211, 238, 255)
VIOLET = (139, 92, 246, 255)
INK = (7, 12, 24, 255)


def px(value: float) -> int:
    return int(value * S)


def font(path: str, size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, px(size))


def gradient() -> Image.Image:
    image = Image.new("RGB", (W, W), INK[:3])
    draw = ImageDraw.Draw(image)
    for y in range(W):
        t = y / (W - 1)
        color = (
            int(6 + 10 * t),
            int(11 + 15 * t),
            int(24 + 28 * t),
        )
        draw.line([(0, y), (W, y)], fill=color)
    return image.convert("RGBA")


def glow(layer: Image.Image, box: tuple[int, int, int, int], color: tuple[int, int, int, int]) -> None:
    overlay = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(overlay).ellipse(box, fill=color)
    layer.alpha_composite(overlay.filter(ImageFilter.GaussianBlur(px(70))))


def spaced_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    typeface: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
    spacing: float,
) -> float:
    x, y = xy
    for char in text:
        draw.text((px(x), px(y)), char, font=typeface, fill=fill)
        x += draw.textlength(char, font=typeface) / S + spacing
    return x


def main() -> None:
    image = gradient()

    # soft studio lighting
    glow(image, (px(-180), px(-260), px(760), px(680)), (34, 211, 238, 40))
    glow(image, (px(420), px(460), px(1240), px(1280)), (139, 92, 246, 46))

    draw = ImageDraw.Draw(image)
    for step in range(0, SIZE, 32):
        draw.line([(px(step), 0), (px(step), W)], fill=(148, 163, 184, 14), width=1)
        draw.line([(0, px(step)), (W, px(step))], fill=(148, 163, 184, 14), width=1)

    # hexagon frame
    cx, cy, radius = 512, 468, 292
    points = [
        (cx + radius * math.cos(math.radians(60 * i - 90)),
         cy + radius * math.sin(math.radians(60 * i - 90)))
        for i in range(6)
    ]
    scaled = [(px(x), px(y)) for x, y in points]
    draw.polygon(scaled, fill=(10, 18, 34, 235), outline=CYAN, width=px(5))
    inner = [
        (cx + (radius - 26) * math.cos(math.radians(60 * i - 90)),
         cy + (radius - 26) * math.sin(math.radians(60 * i - 90)))
        for i in range(6)
    ]
    draw.line([(px(x), px(y)) for x, y in inner] + [(px(inner[0][0]), px(inner[0][1]))],
              fill=(139, 92, 246, 190), width=px(2))

    # NF monogram
    stroke = px(34)
    draw.line([(px(356), px(606)), (px(356), px(330)), (px(486), px(606)), (px(486), px(330))],
              fill=WHITE, width=stroke, joint="curve")
    draw.line([(px(566), px(330)), (px(566), px(606))], fill=WHITE, width=stroke)
    draw.line([(px(566), px(330)), (px(704), px(330))], fill=WHITE, width=stroke)
    draw.line([(px(566), px(466)), (px(674), px(466))], fill=CYAN, width=stroke)

    # app tiles: build / ship / scale
    tiles = [(430, CYAN), (512, VIOLET), (594, WHITE)]
    for x, color in tiles:
        draw.rounded_rectangle([px(x - 27), px(654), px(x + 27), px(708)],
                               radius=px(12), fill=color)
    draw.line([(px(430), px(681)), (px(594), px(681))], fill=(148, 163, 184, 90), width=px(2))

    # wordmark
    wordmark = font(FONT_BOLD, 62)
    x = spaced_text(draw, (286, 812), "NOVA", wordmark, WHITE, 5)
    spaced_text(draw, (x + 10, 812), "FORGE", wordmark, CYAN, 5)
    sub = font(FONT_REG, 22)
    spaced_text(draw, (356, 900), "APPS · ENGINEERING", sub, MUTED, 4.2)

    image.convert("RGB").resize((SIZE, SIZE), Image.LANCZOS).save(OUT, quality=95)
    print(OUT)


if __name__ == "__main__":
    main()
