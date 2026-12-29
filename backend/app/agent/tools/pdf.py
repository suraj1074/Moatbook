"""PDF text: every page, kept in a small cache so repeat reads and searches are instant."""
from __future__ import annotations

import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

import pymupdf  # PyMuPDF

from app.agent.tools.base import ToolError, clip, whole_number
from app.config import Settings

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


def read_pdf(p: Path, path: str, settings: Settings, start: Any, end: Any) -> str:
    """Read a range of pages. `start` and `end` come straight from the model, so they are checked here."""
    pages = pdf_pages(p, settings.pdf_cache_size)
    total = len(pages)
    first = max(1 if start is None else whole_number(start, "start"), 1)
    if first > total:
        raise ToolError(f"{path} has only {total} pages.")
    default_end = first + min(settings.tool_default_pdf_pages, settings.tool_max_pdf_pages) - 1
    last = min(whole_number(end, "end") if end else default_end, total, first + settings.tool_max_pdf_pages - 1)
    out = [f"{path} - pages {first}-{last} of {total}"]
    for n in range(first, last + 1):
        text = pages[n - 1].strip()
        out.append(f"--- page {n} ---\n{text if text else '[no extractable text on this page; it may be a scanned image]'}")
    return clip("\n".join(out), settings.tool_max_chars)
