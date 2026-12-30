"""The tools available for one chat message, and the state they share while it runs."""
from __future__ import annotations

from app.agent.tools.base import FetchFn, ToolContext, ToolError
from app.agent.tools.catalog import build_tools
from app.config import Settings
from app.mcp_bridge import McpBridge
from app.workspace import Workspace


class ToolSession(ToolContext):
    def __init__(
        self,
        ws: Workspace,
        settings: Settings,
        mcp: McpBridge | None = None,
        fetch: FetchFn | None = None,
        user_message: str = "",
    ) -> None:
        super().__init__(ws, settings, mcp, fetch, user_message)
        self.tools = build_tools(self)
        self._by_name = {t.name: t for t in self.tools}

    def specs(self) -> list[dict]:
        return [t.spec(self.settings) for t in self.tools]

    def run(self, name: str, args: dict) -> str:
        tool = self._by_name.get(name)
        if tool is None:
            raise ToolError(f"Unknown tool: {name}")
        try:
            return tool.run(self, args)
        except TypeError as exc:
            raise ToolError(f"Bad arguments for {name}: {exc}") from exc
