"""Read-only tools the model can call. All paths are workspace-relative and sandboxed."""
from __future__ import annotations

import re
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pymupdf  # PyMuPDF

from app.workspace import TEXT_EXTS, Workspace, WorkspaceError

MAX_TOOL_CHARS = 40_000
MAX_PDF_PAGES_PER_CALL = 10


class ToolError(Exception):
    """A problem the model should see and work around (bad path, wrong file type, ...)."""


# ---------------------------------------------------------------- PDF text cache
_PDF_CACHE: OrderedDict[tuple[str, int, int], list[str]] = OrderedDict()
_PDF_CACHE_MAX = 6


def pdf_pages(path: Path) -> list[str]:
    stat = path.stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    if key in _PDF_CACHE:
        _PDF_CACHE.move_to_end(key)
        return _PDF_CACHE[key]
    try:
        with pymupdf.open(path) as doc:
            pages = [page.get_text("text") for page in doc]
    except Exception as exc:  # noqa: BLE001 - corrupt or encrypted PDFs
        raise ToolError(f"Could not open PDF: {exc}") from exc
    _PDF_CACHE[key] = pages
    while len(_PDF_CACHE) > _PDF_CACHE_MAX:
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


def _clip(text: str, limit: int = MAX_TOOL_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [truncated at {limit} characters; narrow the range to see more]"


# ---------------------------------------------------------------- tools
def list_files(ws: Workspace, path: str = "stocks") -> str:
    try:
        entries = ws.list_dir(path)
    except WorkspaceError as exc:
        raise ToolError(exc.message) from exc
    if not entries:
        return f"{path or '.'} is empty."
    lines = []
    for e in entries[:300]:
        if e["type"] == "dir":
            lines.append(f"{e['path']}/")
        else:
            lines.append(f"{e['path']}  ({e['size'] // 1024} KB)" if e["size"] >= 1024 else f"{e['path']}  ({e['size']} B)")
    if len(entries) > 300:
        lines.append(f"... and {len(entries) - 300} more")
    return "\n".join(lines)


def read_file(ws: Workspace, path: str, start_line: int = 1, end_line: int | None = None) -> str:
    p = _resolve_file(ws, path)
    if p.suffix.lower() == ".pdf":
        raise ToolError("This is a PDF. Use read_pdf_pages or search_in_file.")
    if p.suffix.lower() not in TEXT_EXTS:
        raise ToolError(f"Cannot read {p.suffix or 'this'} files as text.")
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    start = max(int(start_line), 1)
    end = min(int(end_line), len(lines)) if end_line else len(lines)
    body = "\n".join(f"{i}: {lines[i - 1]}" for i in range(start, end + 1))
    return _clip(f"{path} - lines {start}-{end} of {len(lines)}\n{body}")


def read_pdf_pages(ws: Workspace, path: str, start_page: int = 1, end_page: int | None = None) -> str:
    p = _resolve_file(ws, path)
    if p.suffix.lower() != ".pdf":
        raise ToolError("Not a PDF. Use read_file.")
    pages = pdf_pages(p)
    total = len(pages)
    start = max(int(start_page), 1)
    if start > total:
        raise ToolError(f"{path} has only {total} pages.")
    end = min(int(end_page) if end_page else start + 4, total, start + MAX_PDF_PAGES_PER_CALL - 1)
    out = [f"{path} - pages {start}-{end} of {total}"]
    for n in range(start, end + 1):
        text = pages[n - 1].strip()
        out.append(f"--- page {n} ---\n{text if text else '[no extractable text on this page; it may be a scanned image]'}")
    return _clip("\n".join(out))


def _snippet(text: str, match: re.Match, width: int = 140) -> str:
    s, e = max(match.start() - width, 0), min(match.end() + width, len(text))
    return re.sub(r"\s+", " ", text[s:e]).strip()


def search_in_file(ws: Workspace, path: str, query: str, max_hits: int = 15) -> str:
    p = _resolve_file(ws, path)
    query = (query or "").strip()
    if not query:
        raise ToolError("query is empty")
    max_hits = max(1, min(int(max_hits), 30))
    phrase = re.compile(re.escape(query), re.IGNORECASE)
    words = [re.compile(re.escape(w), re.IGNORECASE) for w in query.split() if len(w) > 2]

    if p.suffix.lower() == ".pdf":
        pages = pdf_pages(p)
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
        return _clip("\n".join(lines))

    if p.suffix.lower() in TEXT_EXTS:
        text_lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        hits = [(i, line) for i, line in enumerate(text_lines, 1) if phrase.search(line)]
        if not hits:
            return f"No match for '{query}' in {path}."
        lines = [f"{len(hits)} line(s) match '{query}' in {path}:"]
        lines += [f"L{i}: {line.strip()[:300]}" for i, line in hits[:max_hits]]
        return _clip("\n".join(lines))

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


TOOL_SPECS: list[dict] = [
    _spec(
        "list_files",
        "List the files and folders directly inside a workspace folder. Paths are relative to the workspace root, "
        "e.g. 'stocks/TCS/filings'. Defaults to 'stocks' (all stocks).",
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
        f"Read the text of a range of PDF pages (at most {MAX_PDF_PAGES_PER_CALL} pages per call). "
        "Use search_in_file first to find the right pages in a long document.",
        {
            "path": {"type": "string"},
            "start_page": {"type": "integer", "description": "First page, 1-based. Default 1."},
            "end_page": {"type": "integer", "description": "Last page, inclusive. Default start_page + 4."},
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
            "max_hits": {"type": "integer", "description": "Default 15, max 30."},
        },
        ["path", "query"],
    ),
]


def run_tool(ws: Workspace, name: str, tool_input: dict) -> str:
    func = TOOL_FUNCS.get(name)
    if func is None:
        raise ToolError(f"Unknown tool: {name}")
    try:
        return func(ws, **tool_input)
    except TypeError as exc:
        raise ToolError(f"Bad arguments for {name}: {exc}") from exc
