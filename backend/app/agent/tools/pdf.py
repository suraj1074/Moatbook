"""Reading PDFs: page text, kept in a small cache so repeat reads and searches are instant."""
from __future__ import annotations

import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

import pymupdf  # PyMuPDF

from app.agent.tools.base import Tool, ToolContext, ToolError, clip, resolve_file, tool_spec, whole_number
from app.config import Settings
from app.workspace import Workspace

_PDF_CACHE: OrderedDict[tuple[str, int, int], list[str]] = OrderedDict()
_PDF_LOCK = threading.Lock()   # chats run in separate threads and share this cache


def pdf_pages(path: Path, cache_size: int) -> list[str]:
    """The text of every page of a PDF. Shared by page reading, search and the document downloader."""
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


def read_pdf_pages(ws: Workspace, settings: Settings, path: str, start_page: int = 1, end_page: int | None = None) -> str:
    p = resolve_file(ws, path)
    if p.suffix.lower() != ".pdf":
        raise ToolError("Not a PDF. Use read_file.")
    pages = pdf_pages(p, settings.pdf_cache_size)
    total = len(pages)
    start = max(whole_number(start_page, "start_page"), 1)
    if start > total:
        raise ToolError(f"{path} has only {total} pages.")
    default_end = start + min(settings.tool_default_pdf_pages, settings.tool_max_pdf_pages) - 1
    end = min(whole_number(end_page, "end_page") if end_page else default_end, total, start + settings.tool_max_pdf_pages - 1)
    out = [f"{path} - pages {start}-{end} of {total}"]
    for n in range(start, end + 1):
        text = pages[n - 1].strip()
        out.append(f"--- page {n} ---\n{text if text else '[no extractable text on this page; it may be a scanned image]'}")
    return clip("\n".join(out), settings.tool_max_chars)


class ReadPdfPages(Tool):
    name = "read_pdf_pages"

    def spec(self, settings: Settings) -> dict:
        return tool_spec(
            self.name,
            f"Read the text of a range of PDF pages (at most {settings.tool_max_pdf_pages} pages per call). "
            "Use search_in_file first to find the right pages in a long document.",
            {
                "path": {"type": "string"},
                "start_page": {"type": "integer", "description": "First page, 1-based. Default 1."},
                "end_page": {
                    "type": "integer",
                    "description": f"Last page, inclusive. Default start_page + {min(settings.tool_default_pdf_pages, settings.tool_max_pdf_pages) - 1}.",
                },
            },
            ["path"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return read_pdf_pages(ctx.ws, ctx.settings, **args)
