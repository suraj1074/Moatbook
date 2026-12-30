"""The Screener.in and NSE data tools. They are served by the screener-mcp program, so their schemas come from it."""
from __future__ import annotations

import json
from typing import Any

from app.agent.tools.base import URL_RE, Tool, ToolContext, ToolError, clip
from app.config import Settings
from app.mcp_bridge import McpBridge, McpUnavailable

# Screener MCP tools offered to the model. Its portfolio and notebook tools write to its own storage
# and its document-RAG tools need a 1-6 GB ML stack; both overlap with this app and stay off.
SCREENER_TOOLS = {
    "search_company",
    "get_company_overview",
    "get_financials",
    "get_quarterly_results",
    "get_shareholding_pattern",
    "get_peer_comparison",
    "get_document_list",
    "get_company_announcements",
    "analyze_red_flags",
    "get_recent_news",
    "get_analyst_targets",
    "get_insider_trading",
    "get_bulk_deals",
    "get_relative_valuation",
    "get_moat_signals",
    "get_forward_outlook",
    "compare_to_sector",
}
# These are called by the app itself to write financials/screener.md. The model reads that file instead, so it is not
# offered the same data a second time as JSON that it could copy wrongly.
USED_BY_THE_APP = {"get_quarterly_results", "get_financials", "get_shareholding_pattern", "get_peer_comparison"}
MAX_ERROR_CHARS = 4000


class McpTool(Tool):
    """One tool of the data service, passed through unchanged."""

    def __init__(self, spec: dict) -> None:
        self._spec = spec
        self.name = spec["toolSpec"]["name"]

    def spec(self, settings: Settings) -> dict:
        return self._spec

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        assert ctx.mcp is not None
        try:
            text, is_error = ctx.mcp.call(self.name, args)
        except McpUnavailable as exc:
            raise ToolError(str(exc)) from exc
        failed = is_error
        try:
            failed = failed or json.loads(text).get("status") == "error"
        except (ValueError, AttributeError):
            pass
        if failed:
            raise ToolError(clip(text or f"{self.name} failed", MAX_ERROR_CHARS))
        ctx.seen_urls.update(URL_RE.findall(text))   # these links may be downloaded
        return clip(text, ctx.settings.tool_max_chars)


def mcp_tools(bridge: McpBridge) -> list[Tool]:
    """The data-service tools the model may call (not the ones the app uses to build screener.md)."""
    return [McpTool(spec) for spec in bridge.specs() if spec["toolSpec"]["name"] not in USED_BY_THE_APP]
