"""Keyword search: case-insensitive phrase match, with a fallback to pages that contain all the words."""
from __future__ import annotations

import re
from pathlib import Path

from app.agent.tools.base import ToolError
from app.agent.tools.pdf import pdf_pages
from app.agent.tools.search.base import Hit, SearchResult
from app.config import Settings
from app.workspace import TEXT_EXTS

SNIPPET_WIDTH = 140
LINE_CHARS = 300


class KeywordSearch:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def search(self, path: Path, query: str, max_hits: int) -> SearchResult:
        phrase = re.compile(re.escape(query), re.IGNORECASE)
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            return self._search_pdf(path, query, phrase, max_hits)
        if suffix in TEXT_EXTS:
            return self._search_text(path, phrase, max_hits)
        raise ToolError(f"Cannot search {suffix or 'this'} files.")

    def _search_pdf(self, path: Path, query: str, phrase: re.Pattern, max_hits: int) -> SearchResult:
        pages = pdf_pages(path, self.settings.pdf_cache_size)
        words = [re.compile(re.escape(w), re.IGNORECASE) for w in query.split() if len(w) > 2]
        found: list[tuple[int, int, str]] = []   # (occurrences, page number, snippet)
        for number, text in enumerate(pages, 1):
            count = len(phrase.findall(text))
            match = phrase.search(text)
            if not count and len(words) > 1 and all(w.search(text) for w in words):
                count, match = 1, words[0].search(text)
            if count and match:
                found.append((count, number, _snippet(text, match)))
        found.sort(key=lambda f: (-f[0], f[1]))
        hits = [Hit(f"p.{number}", snippet, count) for count, number, snippet in found[:max_hits]]
        return SearchResult(hits, len(found), "page", len(pages))

    def _search_text(self, path: Path, phrase: re.Pattern, max_hits: int) -> SearchResult:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        found = [(number, line) for number, line in enumerate(lines, 1) if phrase.search(line)]
        hits = [Hit(f"L{number}", line.strip()[:LINE_CHARS]) for number, line in found[:max_hits]]
        return SearchResult(hits, len(found), "line")


def _snippet(text: str, match: re.Match) -> str:
    start, end = max(match.start() - SNIPPET_WIDTH, 0), min(match.end() + SNIPPET_WIDTH, len(text))
    return re.sub(r"\s+", " ", text[start:end]).strip()
