"""Publish the promo image + video album to a Telegram channel.

The AI-assistance disclosure is part of the default caption and is always kept.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / "platform" / "state"
DEFAULT_IMAGE = Path(__file__).resolve().parent / "promo-1080.png"
DEFAULT_VIDEO = Path(__file__).resolve().parent / "promo-1080.mp4"
DEFAULT_CAPTION = """<b>أُنشئ هذا المنشور بمساعدة وكيل ذكاء اصطناعي (OpenHands) نيابةً عن صاحب المشروع.</b>

🚀 <b>TempMail Pro — الموقع والتطبيق والبوت متاحون الآن</b>

✅ موقع ويب متجاوب مع الهواتف والحواسيب
✅ تطبيق Android بصيغة APK
✅ بوت تيليجرام عربي/إنجليزي
✅ خدمات خلفية Docker على نفس المنصة

🌐 <b>الموقع:</b>
https://work-1-vhmserxphhsemrey.prod-runtime.all-hands.dev/site/

📱 <b>التطبيق:</b>
https://work-1-vhmserxphhsemrey.prod-runtime.all-hands.dev/downloads/android/latest.apk

🤖 <b>البوت:</b>
https://t.me/to6support13BOT

#TempMail #Privacy #Android #Telegram"""


def load_token() -> str:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if token:
        return token
    env_file = STATE / "telegram.env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("TELEGRAM_BOT_TOKEN is required")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chat", default=os.environ.get("TELEGRAM_CHANNEL", "@SourceForging"))
    parser.add_argument("--image", type=Path, default=DEFAULT_IMAGE)
    parser.add_argument("--video", type=Path, default=DEFAULT_VIDEO)
    parser.add_argument("--caption-file", type=Path)
    parser.add_argument("--pin", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    caption = (
        args.caption_file.read_text(encoding="utf-8").strip()
        if args.caption_file
        else DEFAULT_CAPTION
    )
    for path in (args.image, args.video):
        if not path.is_file() or path.stat().st_size == 0:
            raise SystemExit(f"missing asset: {path}")

    media = [
        {"type": "photo", "media": "attach://photo", "caption": caption, "parse_mode": "HTML"},
        {"type": "video", "media": "attach://video", "supports_streaming": True},
    ]
    if args.dry_run:
        print(json.dumps({"chat": args.chat, "media": media}, ensure_ascii=False, indent=2))
        return 0

    token = load_token()
    with args.image.open("rb") as photo, args.video.open("rb") as video:
        response = httpx.post(
            f"https://api.telegram.org/bot{token}/sendMediaGroup",
            data={"chat_id": args.chat, "media": json.dumps(media, ensure_ascii=False)},
            files={
                "photo": (args.image.name, photo, "image/png"),
                "video": (args.video.name, video, "video/mp4"),
            },
            timeout=180,
        )
    payload = response.json()
    if not payload.get("ok"):
        print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
        return 1

    messages = payload.get("result") or []
    ids = [int(message["message_id"]) for message in messages]
    for message in messages:
        kind = "photo" if "photo" in message else "video" if "video" in message else "message"
        print(f"{kind} {message.get('message_id')} {message.get('media_group_id') or ''}".strip())
    if args.chat.startswith("@") and ids:
        print(f"https://t.me/{args.chat.lstrip('@')}/{ids[0]}")

    if args.pin and ids:
        pin = httpx.post(
            f"https://api.telegram.org/bot{token}/pinChatMessage",
            data={"chat_id": args.chat, "message_id": ids[0], "disable_notification": "false"},
            timeout=30,
        ).json()
        if not pin.get("ok"):
            print(f"pin failed: {pin.get('description', 'unknown error')}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
