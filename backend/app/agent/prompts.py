"""The system prompt is a set of plain markdown files, so it can be edited without touching code.

app/prompts/system.md          always loaded: role, how to work, tools, the rule for the core documents
app/prompts/topics/*.md        loaded by the model on demand with load_instructions (formats, procedures)
app/playbooks/*.md             slash commands (/first-look, /reassess); also loadable by name
Files whose names start with an underscore are internal and not listed.
"""
from __future__ import annotations

from pathlib import Path

from app.agent.commands import PLAYBOOK_DIR, _load

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"
TOPIC_DIR = PROMPT_DIR / "topics"


def topics() -> dict[str, tuple[str, str]]:
    """name -> (description, text), from topics/ and the playbooks."""
    out: dict[str, tuple[str, str]] = {}
    for directory in (TOPIC_DIR, PLAYBOOK_DIR):
        for name, entry in _load(directory).items():
            if not name.startswith("_"):
                out.setdefault(name, entry)
    return out


def topic_text(name: str) -> str:
    entry = topics().get(name)
    if entry is None:
        raise KeyError(name)
    return entry[1]


def build_system_prompt() -> str:
    listing = "\n".join(f"- {name}: {desc}" for name, (desc, _text) in sorted(topics().items()))
    base = (PROMPT_DIR / "system.md").read_text(encoding="utf-8")
    return base.replace("{topics}", listing or "(none)")
