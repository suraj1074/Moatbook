"""Adding a peer of the active company, so that its financials and documents can be collected and compared."""
from __future__ import annotations

import json
from typing import Any

from app.agent.tools.base import Tool, ToolContext, ToolError, tool_spec
from app.config import Settings
from app.mcp_bridge import McpUnavailable
from app.workspace import WorkspaceError


class AddPeer(Tool):
    name = "add_peer"

    def spec(self, settings: Settings) -> dict:
        return tool_spec(
            self.name,
            "Add a peer of a company: it makes a folder for the peer (stocks/<PEER>/, the same layout as any stock) so that "
            "refresh_financials, download_document and the other tools can be used on it. The explorer groups the peer under the "
            "company. Call it ONLY after the user has confirmed, in this conversation, that this peer should be researched. "
            f"A company can have at most {settings.peers_max} peers; the app refuses more. A peer that already has a folder is only linked.",
            {
                "stock": {"type": "string", "description": "NSE symbol of the company being researched (it must have a stock folder)."},
                "peer": {"type": "string", "description": "NSE symbol of the peer."},
                "name": {"type": "string", "description": "Optional: the peer's name."},
            },
            ["stock", "peer"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return self._add(ctx, **args)

    def _add(self, ctx: ToolContext, stock: str, peer: str, name: str | None = None) -> str:
        ws, limit = ctx.ws, ctx.settings.peers_max
        subject, symbol = (stock or "").strip().upper(), (peer or "").strip().upper()
        if ws.valid_stock(subject) is None:
            raise ToolError(f"There is no stock folder '{stock}'. Ask the user to add the company first.")
        found_name = None
        if symbol and ws.valid_stock(symbol) is None:
            # A folder is only made for a company the data service knows, so a mistyped symbol does not leave an empty folder.
            found_name = self._verify(ctx, symbol)
        try:
            symbol, created = ws.add_peer(subject, symbol, name or found_name, limit)
        except WorkspaceError as exc:
            raise ToolError(exc.message) from exc
        count = len(ws.peers_of(subject))
        if created:
            ctx.changed.append(f"stocks/{symbol}")
            what = f"Made the reference folder stocks/{symbol}."
        else:
            what = f"stocks/{symbol} already exists, so it was only linked as a peer of {subject}."
        return (
            f"{what} {subject} now has {count} of at most {limit} peers. Next: refresh_financials with stock={symbol}, "
            f"then download documents into it only for what the question needs."
        )

    @staticmethod
    def _verify(ctx: ToolContext, symbol: str) -> str:
        """The company's name from the data service, or a ToolError when it does not know the symbol."""
        if ctx.mcp is None or ctx.mcp.status != "ready":
            raise ToolError("The data service is not available, so the peer cannot be checked. Try again shortly.")
        try:
            text, is_error = ctx.mcp.call("search_company", {"query": symbol}, timeout=ctx.settings.company_search_timeout_s)
            payload = json.loads(text)
        except (McpUnavailable, ValueError) as exc:
            raise ToolError(f"The peer could not be checked: {exc}") from exc
        results = [] if is_error or payload.get("status") == "error" else (payload.get("data") or {}).get("results", [])
        for item in results:
            if str(item.get("symbol", "")).strip().upper() == symbol:
                return str(item.get("name", ""))[:120]
        raise ToolError(f"The data service has no company with the symbol '{symbol}'. Use search_company to find the right symbol.")
