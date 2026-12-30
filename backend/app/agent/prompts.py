"""The system prompt is plain markdown, so it can be edited without touching code.

app/prompts/system.md          always loaded: role, how to work, tools, the rule for the core documents
app/skills/<name>/SKILL.md     detailed instructions, listed in the prompt by name and description; the model loads one
                               on demand with load_instructions (see agent/skills.py for the format)
"""
from __future__ import annotations

from pathlib import Path

from app.agent.skills import load_skills, read_bundled_file

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"


def topics() -> dict[str, tuple[str, str]]:
    """name -> (description, text) of the skills the model may load."""
    return {name: (s.description, s.body) for name, s in load_skills().items() if s.model_invocable}


def topic_text(name: str) -> str:
    entry = topics().get(name)
    if entry is None:
        raise KeyError(name)
    return entry[1]


def topic_files(name: str) -> tuple[str, ...]:
    skill = load_skills().get(name)
    return skill.files if skill and skill.model_invocable else ()


def topic_file_text(name: str, file: str) -> str:
    skill = load_skills().get(name)
    if skill is None or not skill.model_invocable:
        raise KeyError(name)
    return read_bundled_file(skill, file)


def build_system_prompt() -> str:
    listing = "\n".join(f"- {name}: {desc}" for name, (desc, _text) in sorted(topics().items()))
    base = (PROMPT_DIR / "system.md").read_text(encoding="utf-8")
    return base.replace("{topics}", listing or "(none)")
