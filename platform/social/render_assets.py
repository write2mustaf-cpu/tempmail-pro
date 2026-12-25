"""Render the TempMail Pro social image and a short MP4 promo.

Requires Pillow, qrcode, arabic-reshaper and ffmpeg on PATH.
Outputs live in platform/social/.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import arabic_reshaper
import qrcode
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
ICON = ROOT / "platform/web/assets/icon-512.png"
SITE = "https://work-1-vhmserxphhsemrey.prod-runtime.all-hands.dev/site/"
APK = "https://work-1-vhmserxphhsemrey.prod-runtime.all-hands.dev/downloads/android/latest.apk"
BOT = "https://t.me/to6support13BOT"

BRAND = (103, 80, 164)
STRONG = (79, 55, 139)
SOFT = (237, 230, 251)
WHITE = (255, 255, 255)
MUTED = (214, 202, 239)
GREEN = (70, 200, 130)

AR_BOLD = "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf"
AR_REG = "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf"
EN_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
EN_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def ar(text: str) -> str:
    return arabic_reshaper.reshape(text)


# Pillow applies bidi again when Raqm is available. The strings above are already
# shaped, so force LTR to keep the visual order produced by arabic_reshaper.
_orig_text = ImageDraw.ImageDraw.text
_orig_bbox = ImageDraw.ImageDraw.textbbox


def _ltr_text(self, xy, text, *args, **kwargs):
    kwargs.setdefault("direction", "ltr")
    return _orig_text(self, xy, text, *args, **kwargs)


def _ltr_bbox(self, xy, text, *args, **kwargs):
    kwargs.setdefault("direction", "ltr")
    return _orig_bbox(self, xy, text, *args, **kwargs)


ImageDraw.ImageDraw.text = _ltr_text
ImageDraw.ImageDraw.textbbox = _ltr_bbox


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def background(width: int, height: int, shift: float = 0.0) -> Image.Image:
    image = Image.new("RGB", (width, height), BRAND)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(
            int(STRONG[i] * (1 - t) + BRAND[i] * t + (8 if i == 0 else 0) * shift)
            for i in range(3)
        )
        draw.line([(0, y), (width, y)], fill=color)
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for cx, cy, radius, alpha in (
        (width - 80, -40, 320, 28),
        (width - 120, height + 40, 380, 22),
        (-60, height - 40, 260, 18),
    ):
        od.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(255, 255, 255, alpha))
    return Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")


def centered(draw: ImageDraw.ImageDraw, text: str, y: int, f: ImageFont.FreeTypeFont, fill, width: int):
    box = draw.textbbox((0, 0), text, font=f)
    draw.text(((width - (box[2] - box[0])) / 2, y), text, font=f, fill=fill)


def pill(draw: ImageDraw.ImageDraw, xy, text: str, f, fill=(255, 255, 255, 34), outline=(255, 255, 255, 70)):
    x, y = xy
    box = draw.textbbox((0, 0), text, font=f)
    w = box[2] - box[0] + 44
    h = box[3] - box[1] + 26
    draw.rounded_rectangle((x, y, x + w, y + h), radius=h // 2, fill=fill, outline=outline, width=2)
    draw.text((x + 22, y + 10), text, font=f, fill=WHITE)
    return w, h


def qr_image(url: str, size: int) -> Image.Image:
    qr = qrcode.QRCode(version=None, box_size=8, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    image = qr.make_image(fill_color="white", back_color=(0, 0, 0, 0)).convert("RGBA")
    return image.resize((size, size), Image.LANCZOS)


def add_icon(image: Image.Image, box: tuple[int, int, int, int]):
    icon = Image.open(ICON).convert("RGBA").resize((box[2] - box[0], box[3] - box[1]), Image.LANCZOS)
    image.paste(icon, (box[0], box[1]), icon)


def scene_one() -> Image.Image:
    image = background(1080, 1080)
    draw = ImageDraw.Draw(image, "RGBA")
    add_icon(image, (390, 120, 690, 420))
    centered(draw, "TempMail Pro", 455, font(EN_BOLD, 92), WHITE, 1080)
    centered(draw, ar("بريد مؤقت. بلا إعلانات."), 580, font(AR_BOLD, 58), SOFT, 1080)
    centered(draw, ar("الموقع والتطبيق والبوت"), 680, font(AR_REG, 36), MUTED, 1080)
    centered(draw, "AI-assisted content", 1000, font(EN_REG, 20), (210, 198, 235), 1080)
    return image


def scene_two() -> Image.Image:
    image = background(1080, 1080, 0.5)
    draw = ImageDraw.Draw(image, "RGBA")
    draw.rounded_rectangle((110, 180, 970, 760), radius=36, fill=(255, 255, 255, 18), outline=(255, 255, 255, 60), width=3)
    draw.rounded_rectangle((110, 180, 970, 250), radius=36, fill=(255, 255, 255, 30))
    for i, color in enumerate(((255, 110, 110), (255, 200, 90), (90, 210, 130))):
        draw.ellipse((145 + i * 36, 202, 163 + i * 36, 220), fill=color)
    centered(draw, ar("موقع ويب متجاوب"), 300, font(AR_BOLD, 66), WHITE, 1080)
    centered(draw, ar("يعمل على الهاتف واللوحي والحاسوب"), 405, font(AR_REG, 38), SOFT, 1080)
    for i, label in enumerate((ar("عنوان فوري"), ar("صندوق وارد"), ar("رموز تحقق"))):
        pill(draw, (190 + i * 240, 520), label, font(AR_REG, 28))
    centered(draw, "AI-assisted content", 1000, font(EN_REG, 20), (210, 198, 235), 1080)
    return image


def scene_three() -> Image.Image:
    image = background(1080, 1080, 0.8)
    draw = ImageDraw.Draw(image, "RGBA")
    draw.rounded_rectangle((650, 150, 930, 800), radius=56, fill=(20, 12, 35, 190), outline=(255, 255, 255, 90), width=4)
    draw.rounded_rectangle((680, 195, 900, 740), radius=26, fill=(255, 255, 255, 18))
    draw.rounded_rectangle((750, 168, 830, 184), radius=8, fill=(255, 255, 255, 80))
    draw.text((90, 270), ar("تطبيق أندرويد"), font=font(AR_BOLD, 58), fill=WHITE)
    draw.text((90, 380), ar("حزمة تثبيت جاهزة"), font=font(AR_REG, 36), fill=SOFT)
    draw.text((90, 470), ar("نفس الوظائف"), font=font(AR_REG, 32), fill=MUTED)
    draw.text((90, 530), ar("والبيانات والتصميم"), font=font(AR_REG, 32), fill=MUTED)
    centered(draw, "AI-assisted content", 1000, font(EN_REG, 20), (210, 198, 235), 1080)
    return image


def scene_four() -> Image.Image:
    image = background(1080, 1080, 1.0)
    draw = ImageDraw.Draw(image, "RGBA")
    add_icon(image, (80, 100, 250, 270))
    centered(draw, ar("بوت تيليجرام"), 330, font(AR_BOLD, 68), WHITE, 1080)
    centered(draw, ar("بريد مؤقت داخل المحادثة"), 440, font(AR_REG, 40), SOFT, 1080)
    centered(draw, ar("جرّبه الآن"), 545, font(AR_BOLD, 44), (190, 245, 210), 1080)
    qr = qr_image(SITE, 250)
    image.paste(qr, (115, 690), qr)
    draw.text((395, 710), "TempMail Pro", font=font(EN_BOLD, 34), fill=WHITE)
    draw.text((395, 760), "Website + Android + Bot", font=font(EN_REG, 26), fill=SOFT)
    draw.text((395, 810), "Scan to open the site", font=font(EN_REG, 24), fill=MUTED)
    centered(draw, "AI-assisted content", 1000, font(EN_REG, 20), (210, 198, 235), 1080)
    return image


def build_image() -> Path:
    image = background(1080, 1080, 0.35)
    draw = ImageDraw.Draw(image, "RGBA")
    add_icon(image, (430, 70, 650, 290))
    centered(draw, "TempMail Pro", 320, font(EN_BOLD, 78), WHITE, 1080)
    centered(draw, ar("بريد مؤقت. بلا إعلانات."), 430, font(AR_BOLD, 54), SOFT, 1080)
    centered(draw, ar("الموقع والتطبيق والبوت"), 520, font(AR_REG, 32), MUTED, 1080)
    for i, label in enumerate((ar("عنوان فوري"), ar("صندوق وارد"), ar("رموز تحقق"))):
        pill(draw, (105 + i * 295, 610), label, font(AR_REG, 26))
    qr = qr_image(SITE, 210)
    image.paste(qr, (105, 760), qr)
    draw.text((345, 775), "TempMail Pro", font=font(EN_BOLD, 32), fill=WHITE)
    draw.text((345, 820), "Website + Android + Bot", font=font(EN_REG, 24), fill=SOFT)
    draw.text((345, 862), "Scan to open the site", font=font(EN_REG, 22), fill=MUTED)
    draw.text((345, 905), "t.me/to6support13BOT", font=font(EN_REG, 22), fill=WHITE)
    centered(draw, "AI-assisted content", 1015, font(EN_REG, 20), (210, 198, 235), 1080)
    path = OUT / "promo-1080.png"
    image.save(path, optimize=True)
    return path


def build_thumbnail() -> Path:
    image = background(1280, 720, 0.25)
    draw = ImageDraw.Draw(image, "RGBA")
    add_icon(image, (80, 80, 300, 300))
    draw.text((340, 100), "TempMail Pro", font=font(EN_BOLD, 74), fill=WHITE)
    draw.text((340, 210), ar("بريد مؤقت. بلا إعلانات."), font=font(AR_BOLD, 46), fill=SOFT)
    draw.text((340, 290), ar("الموقع والتطبيق والبوت"), font=font(AR_REG, 30), fill=MUTED)
    for i, label in enumerate((ar("عنوان فوري"), ar("صندوق وارد"), ar("رموز تحقق"))):
        pill(draw, (340 + i * 220, 370), label, font(AR_REG, 22))
    qr = qr_image(SITE, 190)
    image.paste(qr, (1030, 430), qr)
    draw.text((1030, 635), "Scan to open", font=font(EN_REG, 20), fill=SOFT)
    draw.text((340, 510), "Website  ·  Android APK  ·  Telegram Bot", font=font(EN_REG, 24), fill=SOFT)
    draw.text((340, 560), "t.me/to6support13BOT", font=font(EN_REG, 22), fill=WHITE)
    draw.text((340, 660), "AI-assisted content", font=font(EN_REG, 18), fill=(210, 198, 235))
    path = OUT / "youtube-thumb-1280x720.png"
    image.save(path, optimize=True)
    return path


def build_scenes() -> list[Path]:
    paths = []
    for index, maker in enumerate((scene_one, scene_two, scene_three, scene_four), 1):
        path = OUT / f"scene-{index}.png"
        maker().save(path, optimize=True)
        paths.append(path)
    return paths


def build_video(scenes: list[Path]) -> Path:
    path = OUT / "promo-1080.mp4"
    inputs = []
    for scene in scenes:
        inputs.extend(["-loop", "1", "-t", "5", "-i", str(scene)])
    filters = []
    for index in range(4):
        filters.append(
            f"[{index}:v]scale=1188:1188,zoompan=z='min(zoom+0.0004,1.08)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=120:s=1080x1080:fps=24[v{index}]"
        )
    filters.append(
        "[v0][v1]xfade=transition=fade:duration=1:offset=4[x1];"
        "[x1][v2]xfade=transition=fade:duration=1:offset=8[x2];"
        "[x2][v3]xfade=transition=fade:duration=1:offset=12[outv]"
    )
    command = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "[outv]", "-t", "17",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
        "-movflags", "+faststart", str(path),
    ]
    subprocess.run(command, check=True)
    return path


if __name__ == "__main__":
    print(build_image())
    print(build_thumbnail())
    print(*build_scenes(), sep="\n")
    print(build_video(build_scenes()))
