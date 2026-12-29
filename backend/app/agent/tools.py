"""Read-only tools the model can call. All paths are workspace-relative and sandboxed."""
from __future__ import annotations

import re
import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pymupdf  # PyMuPDF

from app.config import Settings
from app.workspace import TEXT_EXTS, Workspace, WorkspaceError



class ToolError(Exception):
    """A problem the model should see and work around (bad path, wrong file type, ...)."""


# ---------------------------------------------------------------- PDF text cache
_PDF_CACHE: OrderedDict[tuple[str, int, int], list[str]] = OrderedDict()
_PDF_LOCK = threading.Lock()   # chats run in separate threads and share this cache


def pdf_pages(path: Path, cache_size: int) -> list[str]:
    stat = path.stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    with _PDF_LOCK:
        if key in _PDF_CACHE:
            _PDF_CACHE.move_to_end(key)
            return _PDF_CACHE[key]
    try:
        with pymupdf.open(path) as doc:
            pages = [page.get_text("text") for page in doc]
    except Exception as exc:  # noqa: BLE001 - corrupt or encrypted PDFs
        raise ToolError(f"Could not open PDF: {exc}") from exc
    with _PDF_LOCK:   # the slow part, reading the PDF, happens outside the lock
        _PDF_CACHE[key] = pages
        while len(_PDF_CACHE) > cache_size:
            _PDF_CACHE.popitem(last=False)
    return pages


def _resolve_file(ws: Workspace, path: str) -> Path:
    try:
        p = ws.resolve(path)
    except WorkspaceError as exc:
        raise ToolError(exc.message) from exc
    if not p.is_file():
        raise ToolError(f"Not a file: {path}")
    return p


def _whole_number(value: Any, name: str) -> int:
    """Models sometimes send "3" or "abc" for a number. Say what is wrong instead of failing with a vague error."""
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ToolError(f"{name} must be a whole number, not {value!r}.") from None


def _check_text_size(p: Path, path: str, settings: Settings) -> None:
    limit = settings.tool_max_file_mb * 1024 * 1024
    if p.stat().st_size > limit:
        raise ToolError(f"{path} is {p.stat().st_size / 1024 / 1024:.1f} MB, over the {settings.tool_max_file_mb} MB limit for reading text files.")


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [truncated at {limit} characters; narrow the range to see more]"


# ---------------------------------------------------------------- tools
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
    p = _resolve_file(ws, path)
    if p.suffix.lower() == ".pdf":
        raise ToolError("This is a PDF. Use read_pdf_pages or search_in_file.")
    if p.suffix.lower() not in TEXT_EXTS:
        raise ToolError(f"Cannot read {p.suffix or 'this'} files as text.")
    _check_text_size(p, path, settings)
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    start = max(_whole_number(start_line, "start_line"), 1)
    end = min(_whole_number(end_line, "end_line"), len(lines)) if end_line else len(lines)
    body = "\n".join(f"{i}: {lines[i - 1]}" for i in range(start, end + 1))
    return _clip(f"{path} - lines {start}-{end} of {len(lines)}\n{body}", settings.tool_max_chars)


def read_pdf_pages(ws: Workspace, settings: Settings, path: str, start_page: int = 1, end_page: int | None = None) -> str:
    p = _resolve_file(ws, path)
    if p.suffix.lower() != ".pdf":
        raise ToolError("Not a PDF. Use read_file.")
    pages = pdf_pages(p, settings.pdf_cache_size)
    total = len(pages)
    start = max(_whole_number(start_page, "start_page"), 1)
    if start > total:
        raise ToolError(f"{path} has only {total} pages.")
    default_end = start + min(settings.tool_default_pdf_pages, settings.tool_max_pdf_pages) - 1
    end = min(_whole_number(end_page, "end_page") if end_page else default_end, total, start + settings.tool_max_pdf_pages - 1)
    out = [f"{path} - pages {start}-{end} of {total}"]
    for n in range(start, end + 1):
        text = pages[n - 1].strip()
        out.append(f"--- page {n} ---\n{text if text else '[no extractable text on this page; it may be a scanned image]'}")
    return _clip("\n".join(out), settings.tool_max_chars)


def _snippet(text: str, match: re.Match, width: int = 140) -> str:
    s, e = max(match.start() - width, 0), min(match.end() + width, len(text))
    return re.sub(r"\s+", " ", text[s:e]).strip()


def search_in_file(ws: Workspace, settings: Settings, path: str, query: str, max_hits: int | None = None) -> str:
    p = _resolve_file(ws, path)
    query = (query or "").strip()
    if not query:
        raise ToolError("query is empty")
    wanted = _whole_number(max_hits, "max_hits") if max_hits else settings.tool_default_search_hits
    max_hits = max(1, min(wanted, settings.tool_max_search_hits))
    phrase = re.compile(re.escape(query), re.IGNORECASE)
    words = [re.compile(re.escape(w), re.IGNORECASE) for w in query.split() if len(w) > 2]

    if p.suffix.lower() == ".pdf":
        pages = pdf_pages(p, settings.pdf_cache_size)
        hits = []
        for n, text in enumerate(pages, 1):
            count = len(phrase.findall(text))
            m = phrase.search(text)
            if not count and len(words) > 1 and all(w.search(text) for w in words):
                count, m = 1, words[0].search(text)
            if count and m:
                hits.append((count, n, _snippet(text, m)))
        if not hits:
            return f"No match for '{query}' in {path} ({len(pages)} pages)."
        hits.sort(key=lambda h: (-h[0], h[1]))
        lines = [f"{len(hits)} page(s) match '{query}' in {path} ({len(pages)} pages). Best matches:"]
        lines += [f"p.{n} ({c}x): ...{snip}..." for c, n, snip in hits[:max_hits]]
        return _clip("\n".join(lines), settings.tool_max_chars)

    if p.suffix.lower() in TEXT_EXTS:
        _check_text_size(p, path, settings)
        text_lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        hits = [(i, line) for i, line in enumerate(text_lines, 1) if phrase.search(line)]
        if not hits:
            return f"No match for '{query}' in {path}."
        lines = [f"{len(hits)} line(s) match '{query}' in {path}:"]
        lines += [f"L{i}: {line.strip()[:300]}" for i, line in hits[:max_hits]]
        return _clip("\n".join(lines), settings.tool_max_chars)

    raise ToolError(f"Cannot search {p.suffix or 'this'} files.")


# ---------------------------------------------------------------- registry
TOOL_FUNCS: dict[str, Callable[..., str]] = {
    "list_files": list_files,
    "read_file": read_file,
    "read_pdf_pages": read_pdf_pages,
    "search_in_file": search_in_file,
}


def _spec(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict:
    return {
        "toolSpec": {
            "name": name,
            "description": description,
            "inputSchema": {"json": {"type": "object", "properties": properties, "required": required}},
        }
    }


def tool_specs(settings: Settings) -> list[dict]:
    return [
        _spec(
            "list_files",
            "List the files and folders directly inside a workspace folder. Paths are relative to the workspace root, "
            "e.g. 'stocks/TCS/sources/concalls'. Defaults to 'stocks' (all stocks).",
            {"path": {"type": "string", "description": "Folder path relative to the workspace root."}},
            [],
        ),
        _spec(
            "read_file",
            "Read a text file (.md, .txt, .csv, .json) with line numbers. Use start_line/end_line for long files.",
            {
                "path": {"type": "string"},
                "start_line": {"type": "integer", "description": "First line, 1-based. Default 1."},
                "end_line": {"type": "integer", "description": "Last line, inclusive. Default end of file."},
            },
            ["path"],
        ),
        _spec(
            "read_pdf_pages",
            f"Read the text of a range of PDF pages (at most {settings.tool_max_pdf_pages} pages per call). "
            "Use search_in_file first to find the right pages in a long document.",
            {
                "path": {"type": "string"},
                "start_page": {"type": "integer", "description": "First page, 1-based. Default 1."},
                "end_page": {"type": "integer", "description": f"Last page, inclusive. Default start_page + {min(settings.tool_default_pdf_pages, settings.tool_max_pdf_pages) - 1}."},
            },
            ["path"],
        ),
        _spec(
            "search_in_file",
            "Case-insensitive search inside one PDF or text file. For a PDF it returns the matching pages with a "
            "snippet; for text files the matching lines. Use it to locate a topic before reading pages.",
            {
                "path": {"type": "string"},
                "query": {"type": "string", "description": "A word or phrase, e.g. 'net interest margin'."},
                "max_hits": {"type": "integer", "description": f"Default {settings.tool_default_search_hits}, max {settings.tool_max_search_hits}."},
            },
            ["path", "query"],
        ),
    ]


def run_tool(ws: Workspace, settings: Settings, name: str, tool_input: dict) -> str:
    func = TOOL_FUNCS.get(name)
    if func is None:
        raise ToolError(f"Unknown tool: {name}")
    try:
        return func(ws, settings, **tool_input)
    except TypeError as exc:
        raise ToolError(f"Bad arguments for {name}: {exc}") from exc
