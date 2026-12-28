"""Slash commands: a user message that starts with /name is replaced by the playbook of that name
(a markdown file in app/playbooks/). The chat still shows what the user typed."""
from __future__ import annotations

import re
from pathlib import Path

PLAYBOOK_DIR = Path(__file__).resolve().parent.parent / "playbooks"
COMMAND_RE = re.compile(r"^/([a-z][a-z0-9-]{0,40})(?:[ \t]+(.*))?$", re.DOTALL)
DESCRIPTION_RE = re.compile(r"^<!--\s*description:\s*(.*?)\s*-->\s*", re.DOTALL)


def _load(directory: Path = PLAYBOOK_DIR) -> dict[str, tuple[str, str]]:
    commands: dict[str, tuple[str, str]] = {}
    if not directory.is_dir():
        return commands
    for path in sorted(directory.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        m = DESCRIPTION_RE.match(raw)
        description = m.group(1) if m else path.stem
        body = raw[m.end():] if m else raw
        commands[path.stem] = (description, body.strip())
    return commands


def list_commands(directory: Path = PLAYBOOK_DIR) -> list[dict]:
    return [{"name": name, "description": desc} for name, (desc, _body) in _load(directory).items() if not name.startswith("_")]


def playbook_text(name: str, directory: Path = PLAYBOOK_DIR) -> str:
    """The text of any playbook, including internal ones (names starting with _) that are not slash commands."""
    entry = _load(directory).get(name)
    if entry is None:
        raise KeyError(name)
    return entry[1]


def expand_command(text: str, directory: Path = PLAYBOOK_DIR) -> str:
    """'/first-look focus on margins' -> playbook text plus the user's extra words. Other text is returned unchanged."""
    m = COMMAND_RE.match(text.strip())
    if not m:
        return text
    entry = _load(directory).get(m.group(1))
    if entry is None:
        return text
    body = entry[1]
    extra = (m.group(2) or "").strip()
    return f"{body}\n\nExtra instructions from the user: {extra}" if extra else body
