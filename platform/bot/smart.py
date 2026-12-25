"""Message intelligence: OTP extraction, safe links, HTML cleanup and paging."""
from __future__ import annotations

import html
import re
import urllib.parse
from typing import Any

CODE_RE = re.compile(
    r"(?i)(?:code|otp|pin|verification|verify|passcode|token|رمز|كود|التحقق|تحقق)"
    r"[^0-9]{0,24}(\d{4,8})"
    r"|\b(\d{6})\b"
)
URL_RE = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
SHORTENERS = {
    "bit.ly", "t.co", "tinyurl.com", "goo.gl", "ow.ly", "is.gd", "buff.ly",
    "cutt.ly", "shorturl.at", "rb.gy", "s.id", "rebrand.ly", "lnkd.in",
    "t.me", "telegram.me",
}


def clip(value: str, limit: int = 3200) -> str:
    value = str(value or "").strip()
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 1)] + "…"


def strip_html(value: Any) -> str:
    if isinstance(value, list):
        return " ".join(part for part in (strip_html(item) for item in value) if part).strip()
    text = str(value or "")
    text = re.sub(r"(?is)<(script|style|iframe|object).*?</\1>", " ", text)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|li|tr|h[1-6])>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def detect_code(*values: Any) -> str | None:
    text = " ".join(strip_html(value) for value in values if value)
    match = CODE_RE.search(text)
    if not match:
        return None
    return match.group(1) or match.group(2)


def extract_links(*values: Any) -> list[str]:
    found: list[str] = []
    for value in values:
        raw = str(value or "")
        for match in URL_RE.findall(raw):
            link = match.rstrip(".,;:!?،؛")
            if link not in found:
                found.append(link)
    return found[:8]


def display_host(url: str) -> str:
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return url[:80]
    host = (parsed.hostname or "").rstrip(".").lower()
    if not host:
        return url[:80]
    try:
        ascii_host = host.encode("idna").decode("ascii")
    except UnicodeError:
        ascii_host = host
    return ascii_host[:80]


def suspicious_url(url: str) -> tuple[bool, str]:
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return True, "رابط غير صالح"
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"}:
        return True, "بروتوكول غير مشفّر"
    if not host:
        return True, "نطاق مفقود"
    if parsed.scheme != "https":
        return True, "لا يستخدم HTTPS"
    if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host):
        return True, "عنوان IP بدلاً من نطاق"
    if "xn--" in host:
        return True, "نطاق Punycode مشبوه"
    if host in SHORTENERS or any(host.endswith("." + item) for item in SHORTENERS):
        return True, "مختصر روابط يخفي الوجهة"
    if parsed.username or parsed.password:
        return True, "بيانات دخول داخل الرابط"
    if host.count(".") >= 4:
        return True, "نطاق فرعي عميق"
    return False, ""


def safe_link_label(url: str) -> str:
    host = display_host(url)
    suspicious, _ = suspicious_url(url)
    return f"{'⚠️' if suspicious else '🔗'} {host}"[:60]


def split_pages(text: str, limit: int = 2800) -> list[str]:
    text = strip_html(text)
    if not text:
        return [""]
    pages: list[str] = []
    current = ""
    for block in re.split(r"\n{2,}", text):
        block = block.strip()
        if not block:
            continue
        if len(block) > limit:
            for start in range(0, len(block), limit):
                piece = block[start : start + limit]
                if current:
                    pages.append(current)
                    current = ""
                pages.append(piece)
            continue
        candidate = f"{current}\n\n{block}".strip() if current else block
        if len(candidate) <= limit:
            current = candidate
        else:
            pages.append(current)
            current = block
    if current:
        pages.append(current)
    return pages or [text[:limit]]


def sender(value: Any) -> tuple[str, str]:
    if isinstance(value, dict):
        return str(value.get("address") or ""), str(value.get("name") or "")
    return str(value or ""), ""


def message_text(message: dict[str, Any]) -> str:
    for key in ("text", "html", "body", "intro"):
        value = message.get(key)
        if value:
            return strip_html(value)
    return ""


def export_eml(message: dict[str, Any], address: str) -> str:
    from email.message import EmailMessage
    from email.utils import formatdate

    msg = EmailMessage()
    sender_address, sender_name = sender(message.get("from"))
    msg["From"] = f"{sender_name} <{sender_address}>" if sender_name else sender_address
    msg["To"] = address
    msg["Subject"] = str(message.get("subject") or "(no subject)")
    msg["Date"] = formatdate(localtime=False)
    msg["X-TempMailPro-Message-ID"] = str(message.get("id") or "")
    msg.set_content(message_text(message))
    html_body = message.get("html")
    if isinstance(html_body, list):
        html_body = "\n".join(str(item) for item in html_body)
    if html_body:
        try:
            msg.add_alternative(str(html_body), subtype="html")
        except (TypeError, ValueError):
            pass
    return msg.as_string()


def unique_links(*values: Any) -> list[str]:
    result: list[str] = []
    for value in values:
        for link in extract_links(value):
            if link not in result:
                result.append(link)
    return result
