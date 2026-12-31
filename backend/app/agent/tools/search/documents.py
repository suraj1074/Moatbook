"""The `search_documents` tool: one query over all of a company's files, so the model does not have to guess which file to open.

It asks the chosen backend about each file in turn and ranks the files by their best match. What it returns is a map
(file, page or line, snippet); the model then reads the pages with read_file or goes deeper in one file with search_in_file.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from app.agent.tools.base import Tool, ToolContext, ToolError, clip, tool_spec, whole_number
from app.agent.tools.search.backends import make_backend
from app.agent.tools.search.base import SearchResult
from app.config import Settings
from app.workspace import TEXT_EXTS, Workspace, WorkspaceError

SEARCHABLE = TEXT_EXTS | {".pdf"}


def _folder(ws: Workspace, symbol: str, folder: str | None) -> Path:
    """The stock folder, or a subfolder of it the model named (for example sources/concalls)."""
    base = ws.root / "stocks" / symbol
    if not folder or not folder.strip().strip("/"):
        return base
    try:
        p = ws.resolve(f"stocks/{symbol}/{folder.strip().strip('/')}")
    except WorkspaceError as exc:
        raise ToolError(exc.message) from exc
    if not p.is_dir():
        raise ToolError(f"Not a folder in {symbol}: {folder}")
    return p


def _files(ws: Workspace, base: Path, settings: Settings) -> tuple[list[Path], list[str]]:
    """The files that can be searched (never hidden ones, and no text file over the size limit), and notes on what was skipped."""
    found, notes = [], []
    limit = settings.tool_max_file_mb * 1024 * 1024
    for p in sorted(base.rglob("*")):
        if not p.is_file() or p.is_symlink() or p.suffix.lower() not in SEARCHABLE:
            continue
        if any(part.startswith(".") for part in p.relative_to(ws.root).parts):
            continue
        if p.suffix.lower() in TEXT_EXTS and p.stat().st_size > limit:
            notes.append(f"{ws.rel(p)} skipped: over the {settings.tool_max_file_mb} MB limit for text files")
            continue
        found.append(p)
    if len(found) > settings.tool_max_search_files:
        notes.append(f"Only the first {settings.tool_max_search_files} of {len(found)} files were searched; use folder to narrow it")
        found = found[: settings.tool_max_search_files]
    return found, notes


def _strength(result: SearchResult) -> int:
    return max((hit.count or 1 for hit in result.hits), default=0)


def search_documents(ws: Workspace, settings: Settings, stock: str, query: str, folder: str | None = None, max_hits: int | None = None) -> str:
    symbol = ws.valid_stock((stock or "").strip().upper())
    if symbol is None:
        raise ToolError(f"There is no stock folder '{stock}'.")
    query = (query or "").strip()
    if not query:
        raise ToolError("query is empty")
    wanted = whole_number(max_hits, "max_hits") if max_hits else settings.tool_default_search_hits
    max_hits = max(1, min(wanted, settings.tool_max_search_hits))
    files, notes = _files(ws, _folder(ws, symbol, folder), settings)
    backend = make_backend(settings)
    results: list[tuple[Path, SearchResult]] = []
    for p in files:
        try:
            result = backend.search(p, query, settings.tool_search_hits_per_file)
        except ToolError as exc:
            notes.append(f"{ws.rel(p)} could not be searched: {exc}")
            continue
        if result.matches:
            results.append((p, result))
    results.sort(key=lambda r: (-_strength(r[1]), ws.rel(r[0])))
    return clip(_format(ws, results, query, len(files), notes, max_hits), settings.tool_max_chars)


def _format(ws: Workspace, results: list[tuple[Path, SearchResult]], query: str, searched: int, notes: list[str], max_hits: int) -> str:
    if not results:
        lines = [f"No match for '{query}' in {searched} file(s)."]
    else:
        lines = [f"'{query}' matches in {len(results)} of {searched} file(s). Best files first:"]
        shown = 0
        for number, (p, result) in enumerate(results):
            if shown >= max_hits:
                lines.append(f"{len(results) - number} more file(s) match; raise max_hits or narrow with folder.")
                break
            lines.append(f"{ws.rel(p)}: {result.matches} {result.unit}(s) match" + (f" of {result.searched}" if result.searched else ""))
            for hit in result.hits[: max_hits - shown]:
                times = f" ({hit.count}x)" if hit.count else ""
                lines.append(f"  {hit.where}{times}: {_around(hit.text, result.unit)}")
                shown += 1
        lines.append("Read the pages with read_file, or use search_in_file for more matches in one file.")
    lines += notes
    return "\n".join(lines)


def _around(text: str, unit: str) -> str:
    return f"...{text}..." if unit == "page" else text


class SearchDocuments(Tool):
    name = "search_documents"

    def spec(self, settings: Settings) -> dict:
        return tool_spec(
            self.name,
            "Search all of a company's files at once (annual reports, concalls, presentations, ratings, financials, your research notes) "
            "for a word or phrase. Returns the best files with the matching pages or lines and a snippet, so you can find where something "
            "is discussed without guessing the file. Then read the pages with read_file.",
            {
                "stock": {"type": "string", "description": "NSE symbol of an existing stock folder."},
                "query": {"type": "string", "description": "A word or phrase, e.g. 'capex guidance'."},
                "folder": {"type": "string", "description": "Optional: only search inside this subfolder, e.g. sources/concalls or research."},
                "max_hits": {"type": "integer", "description": f"Matches shown in all. Default {settings.tool_default_search_hits}, max {settings.tool_max_search_hits}."},
            },
            ["stock", "query"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return search_documents(ctx.ws, ctx.settings, **args)
