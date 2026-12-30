"""Skills: folders of instructions in the Agent Skills format (https://agentskills.io).

    app/skills/<name>/SKILL.md     YAML front matter (name, description) followed by the instructions in markdown

Front matter:
    name                       must equal the folder name: lowercase letters, digits and hyphens
    description                what the skill does and when to use it (always shown to the model)
    user-invocable             default true: the user can run it as a slash command (/name)
    disable-model-invocation   default false: the model can load it by name with load_skill

Both flag names follow Claude Code, so a skill folder works there too. Other front matter keys are allowed and ignored.

Bundled files: any other file directly inside the skill folder (formats, templates) is listed after the instructions when
the model loads the skill, and the model loads one by name. SKILL.md says when to load it. Skills are read from disk on
every call, so an edit applies without a restart.

Skills are read only from SKILLS_DIR (inside the app code, not the workspace). The model chooses a skill by name from the
list it was given and a bundled file from that skill's own list; it never supplies a path, and the write tools cannot
reach this directory.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

log = logging.getLogger("moatbook.skills")

SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills"
SKILL_FILE = "SKILL.md"
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
FRONT_MATTER_RE = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
MAX_DESCRIPTION = 1024


class SkillError(ValueError):
    """A SKILL.md that does not follow the format."""


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    body: str
    user_invocable: bool = True
    model_invocable: bool = True
    files: tuple[str, ...] = ()


def parse_skill(folder_name: str, raw: str, files: tuple[str, ...] = ()) -> Skill:
    m = FRONT_MATTER_RE.match(raw)
    if not m:
        raise SkillError("missing front matter (--- ... --- at the top)")
    try:
        meta = yaml.safe_load(m.group(1))
    except yaml.YAMLError as exc:
        raise SkillError(f"front matter is not valid YAML: {exc}") from exc
    if not isinstance(meta, dict):
        raise SkillError("front matter must be a mapping")
    name, description = meta.get("name"), meta.get("description")
    if name != folder_name:
        raise SkillError(f"name {name!r} must equal the folder name {folder_name!r}")
    if not NAME_RE.match(name):
        raise SkillError("name must be lowercase letters, digits and hyphens, starting with a letter")
    if not isinstance(description, str) or not description.strip():
        raise SkillError("description is required")
    if len(description) > MAX_DESCRIPTION:
        raise SkillError(f"description is longer than {MAX_DESCRIPTION} characters")
    flags = {}
    for key in ("user-invocable", "disable-model-invocation"):
        value = meta.get(key, key == "user-invocable")
        if not isinstance(value, bool):
            raise SkillError(f"{key} must be true or false")
        flags[key] = value
    return Skill(
        name=name,
        description=" ".join(description.split()),
        body=raw[m.end():].strip(),
        user_invocable=flags["user-invocable"],
        model_invocable=not flags["disable-model-invocation"],
        files=files,
    )


def _bundled_files(folder: Path) -> tuple[str, ...]:
    return tuple(sorted(p.name for p in folder.iterdir() if p.is_file() and not p.is_symlink() and p.name != SKILL_FILE and not p.name.startswith(".")))


def read_bundled_file(skill: Skill, file: str, directory: Path | None = None) -> str:
    """The text of a file bundled with the skill. Only names listed in skill.files are readable, so no path can escape the folder."""
    if file not in skill.files:
        raise KeyError(file)
    return ((directory or SKILLS_DIR) / skill.name / file).read_text(encoding="utf-8")


def model_skills(directory: Path | None = None) -> dict[str, Skill]:
    """The skills the model may load with load_skill (not marked disable-model-invocation)."""
    return {name: s for name, s in load_skills(directory).items() if s.model_invocable}


def load_skills(directory: Path | None = None) -> dict[str, Skill]:
    """All valid skills by name. A broken skill is logged and skipped so one bad edit cannot take the chat down."""
    directory = directory or SKILLS_DIR
    skills: dict[str, Skill] = {}
    if not directory.is_dir():
        return skills
    for path in sorted(directory.glob(f"*/{SKILL_FILE}")):
        if path.is_symlink() or path.parent.is_symlink():
            continue          # a skill is a real folder inside the skills directory, never a link out of it
        try:
            skills[path.parent.name] = parse_skill(path.parent.name, path.read_text(encoding="utf-8"), _bundled_files(path.parent))
        except SkillError as exc:
            log.warning("skipping skill %s: %s", path.parent.name, exc)
    return skills
