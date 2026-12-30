"""Slash commands: a user message that starts with /name is replaced by the instructions of the skill of that name
(app/skills/<name>/SKILL.md, only skills that are user-invocable). The chat still shows what the user typed."""
from __future__ import annotations

import re
from pathlib import Path

from app.agent.skills import load_skills

COMMAND_RE = re.compile(r"^/([a-z][a-z0-9-]{0,40})(?:[ \t]+(.*))?$", re.DOTALL)


def _commands(directory: Path | None) -> dict:
    return {name: s for name, s in load_skills(directory).items() if s.user_invocable}


def list_commands(directory: Path | None = None) -> list[dict]:
    return [{"name": name, "description": s.description} for name, s in _commands(directory).items()]


def expand_command(text: str, directory: Path | None = None) -> str:
    """'/first-look focus on margins' -> the skill's text plus the user's extra words. Other text is returned unchanged."""
    m = COMMAND_RE.match(text.strip())
    if not m:
        return text
    skill = _commands(directory).get(m.group(1))
    if skill is None:
        return text
    extra = (m.group(2) or "").strip()
    return f"{skill.body}\n\nExtra instructions from the user: {extra}" if extra else skill.body
