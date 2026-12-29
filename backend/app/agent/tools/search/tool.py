"""The `search_in_file` tool: validates the request, asks the chosen backend, and formats the answer."""
from __future__ import annotations

from typing import Any

from app.agent.tools.base import Tool, ToolContext, ToolError, check_text_size, clip, resolve_file, tool_spec, whole_number
from app.agent.tools.search.backends import make_backend
from app.agent.tools.search.base import SearchResult
from app.config import Settings
from app.workspace import TEXT_EXTS, Workspace


def search_in_file(ws: Workspace, settings: Settings, path: str, query: str, max_hits: int | None = None) -> str:
    p = resolve_file(ws, path)
    query = (query or "").strip()
    if not query:
        raise ToolError("query is empty")
    wanted = whole_number(max_hits, "max_hits") if max_hits else settings.tool_default_search_hits
    max_hits = max(1, min(wanted, settings.tool_max_search_hits))
    if p.suffix.lower() in TEXT_EXTS:
        check_text_size(p, path, settings)
    result = make_backend(settings).search(p, query, max_hits)
    return clip(_format(result, query, path), settings.tool_max_chars)


def _format(result: SearchResult, query: str, path: str) -> str:
    if result.matches == 0:
        scope = f" ({result.searched} pages)" if result.searched else ""
        return f"No match for '{query}' in {path}{scope}."
    if result.unit == "page":
        lines = [f"{result.matches} page(s) match '{query}' in {path} ({result.searched} pages). Best matches:"]
        for hit in result.hits:
            times = f" ({hit.count}x)" if hit.count else ""
            lines.append(f"{hit.where}{times}: ...{hit.text}...")
    else:
        lines = [f"{result.matches} {result.unit}(s) match '{query}' in {path}:"]
        lines += [f"{hit.where}: {hit.text}" for hit in result.hits]
    return "\n".join(lines)


class SearchInFile(Tool):
    name = "search_in_file"

    def spec(self, settings: Settings) -> dict:
        return tool_spec(
            self.name,
            "Case-insensitive search inside one PDF or text file. For a PDF it returns the matching pages with a "
            "snippet; for text files the matching lines. Use it to locate a topic before reading pages.",
            {
                "path": {"type": "string"},
                "query": {"type": "string", "description": "A word or phrase, e.g. 'net interest margin'."},
                "max_hits": {"type": "integer", "description": f"Default {settings.tool_default_search_hits}, max {settings.tool_max_search_hits}."},
            },
            ["path", "query"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return search_in_file(ctx.ws, ctx.settings, **args)
