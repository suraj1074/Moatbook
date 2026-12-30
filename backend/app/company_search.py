"""Finding a company by name or symbol, for the add-company dialog."""
from __future__ import annotations

import json
from collections import OrderedDict

from app.config import Settings
from app.mcp_bridge import McpBridge, McpUnavailable
from app.workspace import SYMBOL_RE, Workspace

MIN_QUERY_CHARS = 2
MAX_QUERY_CHARS = 60
MAX_NAME_CHARS = 120


class CompanySearch:
    """Asks the data service, remembers recent answers (so typing does not repeat calls), and marks added companies."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._cache: OrderedDict[str, list[dict]] = OrderedDict()

    def search(self, query: str, mcp: McpBridge | None, ws: Workspace) -> dict:
        query = query.strip()
        if not MIN_QUERY_CHARS <= len(query) <= MAX_QUERY_CHARS:
            return {"results": [], "available": True}
        if mcp is None or mcp.status != "ready":
            return {"results": [], "available": False}
        found = self._lookup(query, mcp)
        if found is None:
            return {"results": [], "available": False}
        results = []
        for item in found:
            symbol = str(item.get("symbol", "")).strip().upper()
            if SYMBOL_RE.match(symbol):
                results.append({"symbol": symbol, "name": str(item.get("name", symbol))[:MAX_NAME_CHARS], "added": ws.valid_stock(symbol) is not None})
        return {"results": results[: self.settings.company_search_max_results], "available": True}

    def _lookup(self, query: str, mcp: McpBridge) -> list[dict] | None:
        """The raw matches for a query, from the cache or the data service. None when the service cannot answer."""
        key = query.lower()
        if key in self._cache:
            return self._cache[key]
        try:
            text, is_error = mcp.call("search_company", {"query": query}, timeout=self.settings.company_search_timeout_s)
            payload = json.loads(text)
        except (McpUnavailable, ValueError):
            return None
        found = [] if is_error or payload.get("status") == "error" else (payload.get("data") or {}).get("results", [])
        self._cache[key] = found
        while len(self._cache) > self.settings.company_search_cache_size:
            self._cache.popitem(last=False)
        return found
