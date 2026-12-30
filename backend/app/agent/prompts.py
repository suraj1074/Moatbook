"""The system prompt is plain markdown, so it can be edited without touching code.

app/prompts/system.md          always loaded: role, how to work, tools, the rule for the core documents
app/skills/<name>/SKILL.md     detailed instructions, listed in the prompt by name and description; the model loads one
                               on demand with load_instructions (see agent/skills.py for the format)
"""
from __future__ import annotations

from pathlib import Path

from app.agent.skills import load_skills

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"


def topics() -> dict[str, tuple[str, str]]:
    """name -> (description, text) of the skills the model may load."""
    return {name: (s.description, s.body) for name, s in load_skills().items() if s.model_invocable}


def topic_text(name: str) -> str:
    entry = topics().get(name)
    if entry is None:
        raise KeyError(name)
    return entry[1]


def build_system_prompt() -> str:
    listing = "\n".join(f"- {name}: {desc}" for name, (desc, _text) in sorted(topics().items()))
    base = (PROMPT_DIR / "system.md").read_text(encoding="utf-8")
    return base.replace("{topics}", listing or "(none)")
