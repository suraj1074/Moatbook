"""What a search backend is: given a file and a query, return the best places in it."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass
class Hit:
    where: str                    # "p.12" for a PDF page, "L40" for a line of a text file
    text: str                     # the snippet, or the line
    count: int | None = None      # how often the words occur there, if the backend counts


@dataclass
class SearchResult:
    hits: list[Hit]               # best first, at most the number asked for
    matches: int                  # how many places match in all
    unit: str                     # "page" or "line"
    searched: int | None = None   # how many pages the document has, when it is a PDF


class SearchBackend(Protocol):
    def search(self, path: Path, query: str, max_hits: int) -> SearchResult:
        """Search one PDF or text file. Raise ToolError for a file type it cannot search.

        A backend that builds an index (for example embeddings) should do it lazily on the first query and keep it
        in a cache keyed by the file's path and modification time, as the PDF text cache does.
        """
        ...
