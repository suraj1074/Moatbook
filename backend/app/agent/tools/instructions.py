"""Loading skills (detailed instructions, formats, procedures) on demand, so the main prompt stays short."""
from __future__ import annotations

from typing import Any

from app.agent.prompts import topic_file_text, topic_files, topic_text, topics
from app.agent.tools.base import Tool, ToolContext, ToolError, tool_spec
from app.config import Settings


class LoadInstructions(Tool):
    name = "load_instructions"

    def spec(self, settings: Settings) -> dict:
        names = sorted(topics())
        return tool_spec(
            self.name,
            "Load the instructions of a skill by name (procedures, formats). Load only what the current task needs. Available: " + ", ".join(names) + ". "
            "If the instructions list bundled files, load one by passing its name as file too.",
            {
                "name": {"type": "string", "enum": names},
                "file": {"type": "string", "description": "Optional: a bundled file listed in the skill's instructions, e.g. formats.md."},
            },
            ["name"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return self._load(**args)

    @staticmethod
    def _load(name: str, file: str | None = None) -> str:
        try:
            if file:
                return topic_file_text(name, file)
            text = topic_text(name)
        except KeyError:
            if file and name in topics():
                raise ToolError(f"No bundled file '{file}' in '{name}'. Available: {', '.join(topic_files(name)) or 'none'}.") from None
            raise ToolError(f"No instructions named '{name}'. Available: {', '.join(sorted(topics()))}.") from None
        files = topic_files(name)
        if files:
            text += f"\n\nBundled files (load one with load_instructions name=\"{name}\" and file): {', '.join(files)}"
        return text
