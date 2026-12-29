"""Looking at the workspace: list a folder, read a text file."""
from __future__ import annotations

from typing import Any

from app.agent.tools.base import Tool, ToolContext, ToolError, check_text_size, clip, resolve_file, tool_spec, whole_number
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


def read_file(ws: Workspace, settings: Settings, path: str, start_line: int = 1, end_line: int | None = None) -> str:
    p = resolve_file(ws, path)
    if p.suffix.lower() == ".pdf":
        raise ToolError("This is a PDF. Use read_pdf_pages or search_in_file.")
    if p.suffix.lower() not in TEXT_EXTS:
        raise ToolError(f"Cannot read {p.suffix or 'this'} files as text.")
    check_text_size(p, path, settings)
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    start = max(whole_number(start_line, "start_line"), 1)
    end = min(whole_number(end_line, "end_line"), len(lines)) if end_line else len(lines)
    body = "\n".join(f"{i}: {lines[i - 1]}" for i in range(start, end + 1))
    return clip(f"{path} - lines {start}-{end} of {len(lines)}\n{body}", settings.tool_max_chars)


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
        return tool_spec(
            self.name,
            "Read a text file (.md, .txt, .csv, .json) with line numbers. Use start_line/end_line for long files.",
            {
                "path": {"type": "string"},
                "start_line": {"type": "integer", "description": "First line, 1-based. Default 1."},
                "end_line": {"type": "integer", "description": "Last line, inclusive. Default end of file."},
            },
            ["path"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return read_file(ctx.ws, ctx.settings, **args)
