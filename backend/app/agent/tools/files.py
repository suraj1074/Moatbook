"""Looking at the workspace: list a folder, read a document (text file or PDF)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from app.agent.tools.base import Tool, ToolContext, ToolError, check_text_size, clip, resolve_file, tool_spec, whole_number
from app.agent.tools.pdf import read_pdf
from app.config import Settings
from app.workspace import TEXT_EXTS, Workspace, WorkspaceError


def list_files(ws: Workspace, settings: Settings, path: str = "stocks") -> str:
    try:
        entries = ws.list_dir(path)
    except WorkspaceError as exc:
        raise ToolError(exc.message) from exc
    if not entries:
        return f"{path or '.'} is empty."
    lines = []
    limit = settings.tool_max_list_entries
    for e in entries[:limit]:
        if e["type"] == "dir":
            lines.append(f"{e['path']}/")
        else:
            lines.append(f"{e['path']}  ({e['size'] // 1024} KB)" if e["size"] >= 1024 else f"{e['path']}  ({e['size']} B)")
    if len(entries) > limit:
        lines.append(f"... and {len(entries) - limit} more")
    return "\n".join(lines)


def read_file(ws: Workspace, settings: Settings, path: str, start: Any = None, end: Any = None) -> str:
    """One way to read a document. `start` and `end` are lines for a text file and pages for a PDF."""
    p = resolve_file(ws, path)
    suffix = p.suffix.lower()
    if suffix == ".pdf":
        return read_pdf(p, path, settings, start, end)
    if suffix in TEXT_EXTS:
        return _read_lines(p, path, settings, start, end)
    raise ToolError(f"Cannot read {suffix or 'this'} files. Supported: PDF and text files (.md, .txt, .csv, .json).")


def _read_lines(p: Path, path: str, settings: Settings, start: Any, end: Any) -> str:
    check_text_size(p, path, settings)
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    first = max(1 if start is None else whole_number(start, "start"), 1)
    last = min(whole_number(end, "end"), len(lines)) if end else len(lines)
    body = "\n".join(f"{i}: {lines[i - 1]}" for i in range(first, last + 1))
    return clip(f"{path} - lines {first}-{last} of {len(lines)}\n{body}", settings.tool_max_chars)


class ListFiles(Tool):
    name = "list_files"

    def spec(self, settings: Settings) -> dict:
        return tool_spec(
            self.name,
            "List the files and folders directly inside a workspace folder. Paths are relative to the workspace root, "
            "e.g. 'stocks/TCS/sources/concalls'. Defaults to 'stocks' (all stocks).",
            {"path": {"type": "string", "description": "Folder path relative to the workspace root."}},
            [],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return list_files(ctx.ws, ctx.settings, **args)


class ReadFile(Tool):
    name = "read_file"

    def spec(self, settings: Settings) -> dict:
        pdf_default = min(settings.tool_default_pdf_pages, settings.tool_max_pdf_pages)
        return tool_spec(
            self.name,
            "Read part of a document. A text file (.md, .txt, .csv, .json) is read by LINE and comes back with line numbers. "
            f"A PDF is read by PAGE, at most {settings.tool_max_pdf_pages} pages per call, and each page is marked '--- page N ---'. "
            "For a long document, find the right place with search_in_file first, then read just that range.",
            {
                "path": {"type": "string"},
                "start": {"type": "integer", "description": "First line (text file) or first page (PDF), counting from 1. Default 1."},
                "end": {
                    "type": "integer",
                    "description": "Last line (text file) or last page (PDF), inclusive. "
                    f"Default: the end of a text file, or start + {pdf_default - 1} for a PDF.",
                },
            },
            ["path"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return read_file(ctx.ws, ctx.settings, **args)
