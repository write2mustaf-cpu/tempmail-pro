"""Single source of truth for the bot's hierarchical inline menu tree.

Every callback in this file is a complete, short Telegram callback payload.
Static nodes are rendered by ``Bot.show_node``; dynamic pages are rendered by
their handlers and use ``PAGE_BY_CALLBACK`` for breadcrumbs and navigation.
"""
from __future__ import annotations

from dataclasses import dataclass

MAX_CALLBACK_BYTES = 64


@dataclass(frozen=True)
class Entry:
    label: str
    target: str
    style: str = "primary"
    owner_only: bool = False


@dataclass(frozen=True)
class Node:
    id: str
    title: str
    parent: str | None
    rows: tuple[tuple[Entry, ...], ...] = ()
    owner_only: bool = False


def _e(label: str, target: str, style: str = "primary", owner_only: bool = False) -> Entry:
    return Entry(label, target, style, owner_only)


NODES: dict[str, Node] = {
    "home": Node(
        "home",
        "menu.home",
        None,
        (
            (_e("menu.new", "new", "success"),),
            (_e("menu.mail", "m:mail"), _e("menu.account", "m:account")),
            (_e("menu.services", "m:services"),),
            (_e("menu.owner", "m:owner", "danger", owner_only=True),),
        ),
    ),
    "mail": Node(
        "mail",
        "menu.mail",
        "home",
        (
            (_e("menu.messages", "messages:0"), _e("menu.accounts", "accounts")),
            (_e("menu.domains", "domains"), _e("menu.favorites", "favs")),
        ),
    ),
    "account": Node(
        "account",
        "menu.account",
        "home",
        (
            (_e("menu.profile", "profile"), _e("menu.settings", "settings")),
            (_e("menu.invite", "invite"),),
        ),
    ),
    "services": Node(
        "services",
        "menu.services",
        "home",
        (
            (_e("menu.app", "apk"), _e("menu.site", "site")),
            (_e("menu.status", "status"), _e("menu.request", "appreq")),
        ),
    ),
    "owner": Node(
        "owner",
        "menu.owner",
        "home",
        (
            (_e("menu.owner.stats", "owner:stats"), _e("menu.owner.settings", "m:owner:settings")),
            (_e("menu.owner.security", "m:owner:security"), _e("menu.owner.broadcast", "owner:broadcast")),
            (_e("menu.owner.providers", "owner:providers"), _e("menu.owner.system", "m:owner:system")),
        ),
        owner_only=True,
    ),
    "owner:settings": Node(
        "owner:settings",
        "menu.owner.settings",
        "owner",
        (
            (_e("menu.owner.status", "owner:setpage:status"), _e("menu.owner.accounts", "owner:setpage:accounts")),
            (_e("menu.owner.watch", "owner:setpage:watch"), _e("menu.owner.rates", "owner:setpage:rates")),
            (_e("menu.owner.features_mail", "owner:setpage:features_mail"), _e("menu.owner.features_access", "owner:setpage:features_access")),
            (_e("menu.owner.invite", "owner:setpage:invite"),),
        ),
        owner_only=True,
    ),
    "owner:security": Node(
        "owner:security",
        "menu.owner.security",
        "owner",
        (
            (_e("menu.owner.safety", "owner:safety"), _e("menu.owner.channel", "owner:channel")),
            (_e("menu.owner.ban", "owner:ban", "danger"), _e("menu.owner.unban", "owner:unban", "success")),
        ),
        owner_only=True,
    ),
    "owner:system": Node(
        "owner:system",
        "menu.owner.system",
        "owner",
        (
            (_e("menu.owner.audit", "owner:audit"), _e("menu.owner.errors", "owner:errors")),
            (_e("menu.owner.backup", "owner:backup"), _e("menu.owner.broadcast_delay", "owner:setpage:delay")),
            (_e("menu.owner.reset", "owner:reset", "danger"),),
        ),
        owner_only=True,
    ),
}

# Pages are rendered by command/action handlers, not by ``show_node``.
PAGES: dict[str, Node] = {
    "page:mailbox": Node("page:mailbox", "menu.mailbox", "mail"),
    "page:messages": Node("page:messages", "menu.messages", "mail"),
    "page:inbox:options": Node("page:inbox:options", "menu.inbox_options", "page:messages"),
    "page:accounts": Node("page:accounts", "menu.accounts", "mail"),
    "page:domains": Node("page:domains", "menu.domains", "mail"),
    "page:favorites": Node("page:favorites", "menu.favorites", "mail"),
    "page:profile": Node("page:profile", "menu.profile", "account"),
    "page:invite": Node("page:invite", "menu.invite", "account"),
    "page:settings": Node("page:settings", "menu.settings", "account"),
    "page:apk": Node("page:apk", "menu.app", "services"),
    "page:site": Node("page:site", "menu.site", "services"),
    "page:status": Node("page:status", "menu.status", "services"),
    "page:appreq": Node("page:appreq", "menu.request", "services"),
    "page:read": Node("page:read", "menu.read", "page:messages"),
    "page:attachments": Node("page:attachments", "menu.attachments", "page:read"),
    "page:owner:stats": Node("page:owner:stats", "menu.owner.stats", "owner"),
    "page:owner:broadcast": Node("page:owner:broadcast", "menu.owner.broadcast", "owner"),
    "page:owner:providers": Node("page:owner:providers", "menu.owner.providers", "owner"),
    "page:owner:safety": Node("page:owner:safety", "menu.owner.safety", "owner:security"),
    "page:owner:channel": Node("page:owner:channel", "menu.owner.channel", "owner:security"),
    "page:owner:ban": Node("page:owner:ban", "menu.owner.ban", "owner:security"),
    "page:owner:unban": Node("page:owner:unban", "menu.owner.unban", "owner:security"),
    "page:owner:audit": Node("page:owner:audit", "menu.owner.audit", "owner:system"),
    "page:owner:errors": Node("page:owner:errors", "menu.owner.errors", "owner:system"),
    "page:owner:backup": Node("page:owner:backup", "menu.owner.backup", "owner:system"),
    "page:owner:reset": Node("page:owner:reset", "menu.owner.reset", "owner:system"),
    "page:owner:settings:status": Node("page:owner:settings:status", "menu.owner.status", "owner:settings"),
    "page:owner:settings:accounts": Node("page:owner:settings:accounts", "menu.owner.accounts", "owner:settings"),
    "page:owner:settings:watch": Node("page:owner:settings:watch", "menu.owner.watch", "owner:settings"),
    "page:owner:settings:rates": Node("page:owner:settings:rates", "menu.owner.rates", "owner:settings"),
    "page:owner:settings:features_mail": Node("page:owner:settings:features_mail", "menu.owner.features_mail", "owner:settings"),
    "page:owner:settings:features_access": Node("page:owner:settings:features_access", "menu.owner.features_access", "owner:settings"),
    "page:owner:settings:invite": Node("page:owner:settings:invite", "menu.owner.invite", "owner:settings"),
    "page:owner:settings:delay": Node("page:owner:settings:delay", "menu.owner.broadcast_delay", "owner:system"),
}

ALL_NODES: dict[str, Node] = {**NODES, **PAGES}


PAGE_CALLBACK = {
    "page:mailbox": "mbox:refresh",
    "page:messages": "messages:0",
    "page:inbox:options": "messages:0",
    "page:accounts": "accounts",
    "page:domains": "domains",
    "page:favorites": "favs",
    "page:profile": "profile",
    "page:invite": "invite",
    "page:settings": "settings:0",
    "page:read": "messages:0",
    "page:attachments": "messages:0",
    "page:apk": "apk",
    "page:site": "site",
    "page:status": "status",
    "page:appreq": "appreq",
    "page:owner:stats": "owner:stats",
    "page:owner:broadcast": "owner:broadcast",
    "page:owner:providers": "owner:providers",
    "page:owner:safety": "owner:safety",
    "page:owner:channel": "owner:channel",
    "page:owner:ban": "owner:ban",
    "page:owner:unban": "owner:unban",
    "page:owner:audit": "owner:audit",
    "page:owner:errors": "owner:errors",
    "page:owner:backup": "owner:backup",
    "page:owner:reset": "owner:reset",
    "page:owner:settings:status": "owner:setpage:status",
    "page:owner:settings:accounts": "owner:setpage:accounts",
    "page:owner:settings:watch": "owner:setpage:watch",
    "page:owner:settings:rates": "owner:setpage:rates",
    "page:owner:settings:features_mail": "owner:setpage:features_mail",
    "page:owner:settings:features_access": "owner:setpage:features_access",
    "page:owner:settings:invite": "owner:setpage:invite",
    "page:owner:settings:delay": "owner:setpage:delay",
}

SETTING_SECTIONS = {
    "maintenance": "status",
    "registration_open": "status",
    "max_accounts": "accounts",
    "default_watch_interval": "watch",
    "command_limit": "rates",
    "callback_limit": "rates",
    "allow_new_mailboxes": "features_mail",
    "allow_watch": "features_mail",
    "allow_attachments": "features_mail",
    "allow_exports": "features_access",
    "allow_qr": "features_access",
    "allow_delete_account": "features_access",
    "error_alerts": "features_access",
    "broadcast_delay_ms": "delay",
    "referral_points": "invite",
    "slot_cost": "invite",
    "max_bonus_slots": "invite",
    "invite_link_base": "invite",
}

CALLBACK_PAGE = {
    "new": "page:mailbox",
    "mbox:refresh": "page:mailbox",
    "mbox:delete": "page:mailbox",
    "messages": "page:messages",
    "messages_all": "page:messages",
    "mbox:options": "page:inbox:options",
    "unread": "page:messages",
    "readall": "page:messages",
    "accounts": "page:accounts",
    "domains": "page:domains",
    "favs": "page:favorites",
    "profile": "page:profile",
    "invite": "page:invite",
    "settings": "page:settings",
    "site": "page:site",
    "apk": "page:apk",
    "apkfile": "page:apk",
    "status": "page:status",
    "appreq": "page:appreq",
    "owner": "owner",
    "owner:stats": "page:owner:stats",
    "owner:settings": "owner:settings",
    "owner:safety": "page:owner:safety",
    "owner:channel": "page:owner:channel",
    "owner:ban": "page:owner:ban",
    "owner:unban": "page:owner:unban",
    "owner:broadcast": "page:owner:broadcast",
    "owner:providers": "page:owner:providers",
    "owner:audit": "page:owner:audit",
    "owner:errors": "page:owner:errors",
    "owner:backup": "page:owner:backup",
    "owner:reset": "page:owner:reset",
}

COMMAND_PAGE = {
    "start": "home",
    "menu": "home",
    "help": "home",
    "new": "page:mailbox",
    "mail": "page:mailbox",
    "inbox": "page:mailbox",
    "qr": "page:mailbox",
    "messages": "page:messages",
    "unread": "page:messages",
    "search": "page:messages",
    "readall": "page:messages",
    "clear": "page:messages",
    "read": "page:read",
    "attachments": "page:attachments",
    "accounts": "page:accounts",
    "switch": "page:accounts",
    "remove": "page:accounts",
    "domains": "page:domains",
    "favorites": "page:favorites",
    "profile": "page:profile",
    "invite": "page:invite",
    "points": "page:invite",
    "referral": "page:invite",
    "export": "page:profile",
    "deleteaccount": "page:profile",
    "settings": "page:settings",
    "site": "page:site",
    "apk": "page:apk",
    "apkfile": "page:apk",
    "status": "page:status",
    "backend": "page:status",
    "versions": "page:status",
    "request": "page:appreq",
    "owner": "owner",
    "ownersettings": "owner:settings",
    "config": "owner:settings",
    "safety": "page:owner:safety",
    "audit": "page:owner:audit",
    "maintenance": "page:owner:settings:status",
    "registration": "page:owner:settings:status",
    "maxaccounts": "page:owner:settings:accounts",
    "invitesettings": "page:owner:settings:invite",
    "refsettings": "page:owner:settings:invite",
    "broadcast": "page:owner:broadcast",
    "ban": "page:owner:ban",
    "unban": "page:owner:unban",
    "setchannel": "page:owner:channel",
    "addchannel": "page:owner:channel",
    "delchannel": "page:owner:safety",
    "channels": "page:owner:safety",
    "providers": "page:owner:providers",
    "backup": "page:owner:backup",
    "errors": "page:owner:errors",
}

PREFIX_PAGE = (
    ("messages:", "page:messages"),
    ("ref:", "page:invite"),
    ("read:", "page:read"),
    ("fav:", "page:read"),
    ("favpage:", "page:favorites"),
    ("exportmsg:", "page:read"),
    ("delete:", "page:read"),
    ("delok:", "page:read"),
    ("attlist:", "page:attachments"),
    ("attpage:", "page:attachments"),
    ("att:", "page:attachments"),
    ("acct:", "page:accounts"),
    ("acctpage:", "page:accounts"),
    ("acctmenu:", "page:accounts"),
    ("acctlabel:", "page:accounts"),
    ("acctpin:", "page:accounts"),
    ("acctdel:", "page:accounts"),
    ("acctdelok:", "page:accounts"),
    ("newdom:", "page:domains"),
    ("dompage:", "page:domains"),
    ("settings:", "page:settings"),
    ("lang:", "page:settings"),
    ("notif:", "page:settings"),
    ("interval:", "page:settings"),
    ("prefdom:", "page:settings"),
    ("appreq:", "page:appreq"),
    ("owner:prov:", "page:owner:providers"),
    ("provpage:", "page:owner:providers"),
    ("owner:setpage:", "page:owner:settings:status"),
    ("owner:set:", "page:owner:settings:status"),
)


def node(node_id: str) -> Node | None:
    return ALL_NODES.get(node_id)


def callback_for_node(node_id: str) -> str:
    return PAGE_CALLBACK.get(node_id, f"m:{node_id}")


def node_from_callback(data: str) -> str | None:
    if data.startswith("m:"):
        candidate = data[2:]
        return candidate if candidate in ALL_NODES else None
    return None


def page_for_command(command: str) -> str | None:
    return COMMAND_PAGE.get(command)


def page_for_callback(data: str) -> str | None:
    if data in {"menu", "start"}:
        return "home"
    if data.startswith("m:"):
        return node_from_callback(data)
    if data in CALLBACK_PAGE:
        return CALLBACK_PAGE[data]
    if data.startswith("owner:setpage:"):
        section = data.split(":", 2)[2]
        return f"page:owner:settings:{section}"
    for prefix, page in PREFIX_PAGE:
        if data.startswith(prefix):
            if prefix == "owner:set:":
                key = data.split(":", 2)[2].split(":", 1)[0]
                section = SETTING_SECTIONS.get(key, "status")
                return f"page:owner:settings:{section}"
            return page
    return None


def parent(node_id: str) -> str | None:
    item = ALL_NODES.get(node_id)
    return item.parent if item else None


def depth(node_id: str) -> int:
    value = 0
    seen: set[str] = set()
    current = node_id
    while current and current not in seen:
        seen.add(current)
        current = parent(current) or ""
        if current:
            value += 1
    return value


def breadcrumb_keys(node_id: str) -> list[str]:
    keys: list[str] = []
    seen: set[str] = set()
    current: str | None = node_id
    while current and current not in seen:
        seen.add(current)
        item = ALL_NODES.get(current)
        if item:
            keys.append(item.title)
        current = parent(current)
    return list(reversed(keys))


def nav_parent(node_id: str) -> str | None:
    item = ALL_NODES.get(node_id)
    if item is None:
        return "home"
    if item.parent is None:
        return None
    return item.parent


def owner_section_for_key(key: str) -> str:
    return SETTING_SECTIONS.get(key, "status")


def callback_lengths() -> list[tuple[str, int]]:
    values: list[tuple[str, int]] = []
    for item in ALL_NODES.values():
        for row in item.rows:
            for entry in row:
                values.append((entry.target, len(entry.target.encode("utf-8"))))
    for data in CALLBACK_PAGE:
        values.append((data, len(data.encode("utf-8"))))
    for data in PAGE_CALLBACK.values():
        values.append((data, len(data.encode("utf-8"))))
    for prefix, _ in PREFIX_PAGE:
        values.append((prefix, len(prefix.encode("utf-8"))))
    return values


def invalid_callbacks() -> list[tuple[str, int]]:
    return [item for item in callback_lengths() if item[1] > MAX_CALLBACK_BYTES]
