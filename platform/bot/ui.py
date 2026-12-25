"""Telegram markup helpers shared by every bot screen."""
from __future__ import annotations

import copy
from typing import Any, Iterable

STYLES = {"primary", "success", "danger"}
DANGER_WORDS = (
    "حذف",
    "إلغاء",
    "الغاء",
    "إيقاف",
    "ايقاف",
    "حظر",
    "مسح",
    "إزالة",
    "ازالة",
    "delete",
    "cancel",
    "remove",
    "clear",
    "ban",
    "stop",
)
SUCCESS_WORDS = (
    "جديد",
    "إنشاء",
    "انشاء",
    "نسخ",
    "تأكيد",
    "تاكيد",
    "حفظ",
    "تشغيل",
    "تفعيل",
    "إرسال",
    "ارسال",
    "new",
    "create",
    "copy",
    "confirm",
    "save",
    "enable",
    "send",
)


def style_for(text: str, callback_data: str = "", url: str = "") -> str:
    lowered = f"{text} {callback_data}".casefold()
    if any(word.casefold() in lowered for word in DANGER_WORDS):
        return "danger"
    if any(word.casefold() in lowered for word in SUCCESS_WORDS):
        return "success"
    return "primary"


def _normalize_button(button: Any) -> Any:
    if not isinstance(button, dict):
        return button
    item = dict(button)
    if str(item.get("callback_data") or "").startswith("menu:section:"):
        item.pop("style", None)
        return item
    if "style" not in item or item.get("style") not in STYLES:
        item["style"] = style_for(
            str(item.get("text") or ""),
            str(item.get("callback_data") or ""),
            str(item.get("url") or ""),
        )
    return item


def normalize_markup(markup: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(markup, dict):
        return markup
    result = copy.deepcopy(markup)
    for key in ("inline_keyboard", "keyboard"):
        rows = result.get(key)
        if isinstance(rows, list):
            result[key] = [
                [_normalize_button(button) for button in row]
                for row in rows
                if isinstance(row, list)
            ]
    return result


def btn(
    text: str,
    callback_data: str | None = None,
    *,
    style: str | None = None,
    url: str | None = None,
    copy_text: str | None = None,
    plain: bool = False,
    **extra: Any,
) -> dict[str, Any]:
    item: dict[str, Any] = {"text": text}
    if callback_data is not None:
        item["callback_data"] = callback_data
    if url:
        item["url"] = url
    if copy_text:
        item["copy_text"] = {"text": copy_text}
    item.update(extra)
    if plain:
        item.pop("style", None)
    else:
        item["style"] = style if style in STYLES else style_for(text, callback_data or "", url or "")
    return item


def inline(rows: Iterable[Iterable[dict[str, Any]]]) -> dict[str, Any]:
    return {"inline_keyboard": [list(row) for row in rows]}


def reply(rows: Iterable[Iterable[dict[str, Any]]]) -> dict[str, Any]:
    return {"keyboard": [list(row) for row in rows], "resize_keyboard": True, "is_persistent": True}


def home_row() -> list[dict[str, Any]]:
    return [btn("🏠 الرئيسية", "menu", style="primary")]


def with_home(rows: list[list[dict[str, Any]]]) -> list[list[dict[str, Any]]]:
    if any(
        str(button.get("callback_data") or "") in {"menu", "start"}
        for row in rows
        for button in row
        if isinstance(button, dict)
    ):
        return rows
    return rows + [home_row()]


def with_back(rows: list[list[dict[str, Any]]], back: str = "menu") -> list[list[dict[str, Any]]]:
    return rows + [[btn("⬅️ رجوع", back, style="primary"), btn("🏠 الرئيسية", "menu", style="primary")]]
