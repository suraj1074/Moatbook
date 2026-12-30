"""Refreshing financials/screener.md from Screener. The numbers are written by code, never by the model."""
from __future__ import annotations

import json
from typing import Any

from app.agent.tools.base import Tool, ToolContext, ToolError, tool_spec
from app.config import Settings
from app.financials import refresh as refresh_screener_data
from app.mcp_bridge import McpUnavailable


class RefreshFinancials(Tool):
    name = "refresh_financials"

    def spec(self, settings: Settings) -> dict:
        return tool_spec(
            self.name,
            "Fetch the Screener data for a company and write financials/screener.md (top ratios, 8 quarters, 10 years of P&L, balance "
            "sheet, cash flows, ratios, shareholding, peers) exactly as Screener has it. The numbers are written by code, so never retype "
            "them; read the file instead. Use at the start of a first look and whenever the figures may be stale.",
            {"stock": {"type": "string", "description": "NSE symbol of an existing stock folder."}},
            ["stock"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return self._refresh(ctx, **args)

    def _refresh(self, ctx: ToolContext, stock: str) -> str:
        symbol = ctx.ws.valid_stock((stock or "").strip().upper())
        if symbol is None:
            raise ToolError(f"There is no stock folder '{stock}'. Ask the user to add the company first.")
        if ctx.mcp is None:
            raise ToolError("The data service is switched off, so financials cannot be refreshed.")
        mcp = ctx.mcp

        def call(name: str, args: dict) -> dict:
            try:
                text, is_error = mcp.call(name, args, timeout=ctx.settings.refresh_timeout_s)
            except McpUnavailable as exc:
                raise ValueError(str(exc)) from exc
            payload = json.loads(text)
            if is_error or payload.get("status") == "error":
                raise ValueError(str(payload.get("reason") or "data tool error")[:100])
            return payload.get("data") or {}

        result = refresh_screener_data(ctx.ws, call, symbol, ctx.settings.screener_annual_years)
        if not result.fetched:
            raise ToolError(f"Nothing could be fetched from Screener ({'; '.join(result.failed.values())[:200]}). Try again later.")
        ctx.changed.append(result.path)
        return result.summary() + " Read it with read_file or search_in_file. The figures are Screener's; do not retype them."
