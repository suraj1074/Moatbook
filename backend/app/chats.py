"""Saved chats: one JSON file per chat in workspace/.chats/<company>/<id>.json.

The folder is hidden, so it never shows in the file tree and the AI's file tools cannot read it, but it lives
inside the workspace and is copied with every backup. The messages are stored exactly as the UI sends them.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import secrets
from pathlib import Path

from app.edits import write_atomic
from app.workspace import SYMBOL_RE, Workspace

GENERAL = "_general"
ID_RE = re.compile(r"^[a-f0-9]{12}$")
MAX_BYTES = 8 * 1024 * 1024
MAX_TITLE = 80
DEFAULT_TITLE = "New chat"


class ChatError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.message, self.status = message, status


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def clean_title(title: str | None) -> str:
    text = re.sub(r"\s+", " ", title or "").strip()
    return text[:MAX_TITLE] or DEFAULT_TITLE


def _dir(ws: Workspace, key: str) -> Path:
    if key != GENERAL and not SYMBOL_RE.fullmatch(key or ""):
        raise ChatError("Invalid company")
    return ws.root / ".chats" / key


def _path(ws: Workspace, key: str, chat_id: str) -> Path:
    if not ID_RE.match(chat_id or ""):
        raise ChatError("Invalid chat id")
    return _dir(ws, key) / f"{chat_id}.json"


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ChatError("That chat could not be read.", 500) from exc


def _summary(chat: dict) -> dict:
    return {"id": chat["id"], "title": chat["title"], "created": chat["created"], "updated": chat["updated"], "count": len(chat["messages"])}


def list_chats(ws: Workspace, key: str) -> list[dict]:
    d = _dir(ws, key)
    out = []
    if d.is_dir():
        for p in d.glob("*.json"):
            if ID_RE.match(p.stem):
                try:
                    out.append(_summary(_read(p)))
                except ChatError:
                    continue  # one damaged file must not hide the others
    return sorted(out, key=lambda c: c["updated"], reverse=True)


def create(ws: Workspace, key: str, title: str | None = None, messages: list | None = None) -> dict:
    chat = {
        "id": secrets.token_hex(6), "key": key, "title": clean_title(title),
        "created": _now(), "updated": _now(), "messages": _check_messages(messages or []),
    }
    _save(ws, chat)
    return chat


def get(ws: Workspace, key: str, chat_id: str) -> dict:
    p = _path(ws, key, chat_id)
    if not p.is_file():
        raise ChatError("Chat not found.", 404)
    return _read(p)


def update(ws: Workspace, key: str, chat_id: str, title: str | None = None, messages: list | None = None) -> dict:
    chat = get(ws, key, chat_id)
    if title is not None:
        chat["title"] = clean_title(title)
    if messages is not None:
        chat["messages"] = _check_messages(messages)
    chat["updated"] = _now()
    _save(ws, chat)
    return chat


def delete(ws: Workspace, key: str, chat_id: str) -> None:
    p = _path(ws, key, chat_id)
    if not p.is_file():
        raise ChatError("Chat not found.", 404)
    p.unlink()


def _check_messages(messages: list) -> list:
    if not isinstance(messages, list) or any(not isinstance(m, dict) for m in messages):
        raise ChatError("messages must be a list of objects.")
    return messages


def _save(ws: Workspace, chat: dict) -> None:
    text = json.dumps(chat, ensure_ascii=False)
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise ChatError("This chat is too large to save. Start a new chat.", 413)
    write_atomic(_dir(ws, chat["key"]) / f"{chat['id']}.json", text)
