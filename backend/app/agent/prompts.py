"""The system prompt is plain markdown, so it can be edited without touching code.

app/prompts/system.md          always loaded: role, how to work, tools, the rule for the core documents
app/skills/<name>/SKILL.md     task procedures, listed in the prompt by name and description; the model loads one on
                               demand with load_skill (see agent/skills.py for the format)
"""
from __future__ import annotations

from pathlib import Path

from app.agent.skills import model_skills

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"


def build_system_prompt() -> str:
    listing = "\n".join(f"- {name}: {s.description}" for name, s in sorted(model_skills().items()))
    base = (PROMPT_DIR / "system.md").read_text(encoding="utf-8")
    return base.replace("{skills}", listing or "(none)")
