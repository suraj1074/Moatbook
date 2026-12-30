"""Loading detailed instructions (formats, procedures) on demand, so the main prompt stays short."""
from __future__ import annotations

from typing import Any

from app.agent.prompts import topic_text, topics
from app.agent.tools.base import Tool, ToolContext, ToolError, tool_spec
from app.config import Settings


class LoadInstructions(Tool):
    name = "load_instructions"

    def spec(self, settings: Settings) -> dict:
        names = sorted(topics())
        return tool_spec(
            self.name,
            "Load a set of detailed instructions by name (formats, procedures). Load only what the current task needs. Available: " + ", ".join(names) + ".",
            {"name": {"type": "string", "enum": names}},
            ["name"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return self._load(**args)

    @staticmethod
    def _load(name: str) -> str:
        try:
            return topic_text(name)
        except KeyError:
            raise ToolError(f"No instructions named '{name}'. Available: {', '.join(sorted(topics()))}.") from None
