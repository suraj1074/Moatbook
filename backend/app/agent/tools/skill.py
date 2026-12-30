"""Loading a skill (a procedure, with its bundled formats and templates) on demand, so the main prompt stays short."""
from __future__ import annotations

from typing import Any

from app.agent.skills import model_skills, read_bundled_file
from app.agent.tools.base import Tool, ToolContext, ToolError, tool_spec
from app.config import Settings


class LoadSkill(Tool):
    name = "load_skill"

    def spec(self, settings: Settings) -> dict:
        names = sorted(model_skills())
        return tool_spec(
            self.name,
            "Load a skill by name: the procedure for one kind of task, with its formats. Load only what the current task needs. Available: " + ", ".join(names) + ". "
            "If the skill lists bundled files, load one by passing its name as file too.",
            {
                "name": {"type": "string", "enum": names},
                "file": {"type": "string", "description": "Optional: a bundled file listed in the skill, e.g. formats.md."},
            },
            ["name"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return self._load(**args)

    @staticmethod
    def _load(name: str, file: str | None = None) -> str:
        skill = model_skills().get(name)
        if skill is None:
            raise ToolError(f"No skill named '{name}'. Available: {', '.join(sorted(model_skills()))}.")
        if file:
            try:
                return read_bundled_file(skill, file)
            except KeyError:
                raise ToolError(f"No bundled file '{file}' in skill '{name}'. Available: {', '.join(skill.files) or 'none'}.") from None
        if not skill.files:
            return skill.body
        return f"{skill.body}\n\nBundled files (load one with load_skill, name=\"{name}\" and file): {', '.join(skill.files)}"
