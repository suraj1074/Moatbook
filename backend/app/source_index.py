"""What has already been downloaded for one company, so the same document is never fetched or saved twice.

The record is a hidden file next to the documents (stocks/<SYMBOL>/sources/.downloads.json). Hidden files are not shown
in the file tree and cannot be read by the AI. A document is the same if it came from the same link, or if its content is
identical, whatever it was named. Files the user added by hand count for the content check too.
"""
from __future__ import annotations

import hashlib
import json
from typing import BinaryIO
from urllib.parse import urlsplit

from app.workspace import Workspace, write_atomic

INDEX_NAME = ".downloads.json"
READ_BYTES = 1024 * 1024


def normalise(url: str) -> str:
    """The link without its #fragment, which never changes what the server sends."""
    return urlsplit(url.strip())._replace(fragment="").geturl()


def fingerprint(file: BinaryIO) -> tuple[str, int]:
    """(sha256, size in bytes) of a file, read in pieces. The file is rewound afterwards."""
    digest, size = hashlib.sha256(), 0
    file.seek(0)
    while chunk := file.read(READ_BYTES):
        digest.update(chunk)
        size += len(chunk)
    file.seek(0)
    return digest.hexdigest(), size


class SourceIndex:
    def __init__(self, ws: Workspace, symbol: str) -> None:
        self.ws = ws
        self.sources = ws.root / "stocks" / symbol / "sources"
        self.path = self.sources / INDEX_NAME
        self.entries: list[dict] = self._load()

    def _load(self) -> list[dict]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _existing(self, rel: str) -> str | None:
        return rel if (self.ws.root / rel).is_file() else None

    def by_url(self, url: str) -> str | None:
        """The workspace path of the file this link saved before, if that file is still there."""
        wanted = normalise(url)
        return next((p for e in self.entries if e.get("url") == wanted and (p := self._existing(e.get("path", "")))), None)

    def by_content(self, sha256: str, size: int) -> str | None:
        """The workspace path of a file with exactly this content, whether we saved it or the user added it."""
        found = next((p for e in self.entries if e.get("sha256") == sha256 and (p := self._existing(e.get("path", "")))), None)
        if found:
            return found
        if not self.sources.is_dir():
            return None
        for path in self.sources.rglob("*"):
            if path.is_file() and not path.name.startswith(".") and path.stat().st_size == size:
                with open(path, "rb") as fh:
                    if fingerprint(fh)[0] == sha256:
                        return self.ws.rel(path)
        return None

    def add(self, url: str, rel_path: str, sha256: str) -> None:
        self.entries = [e for e in self.entries if e.get("path") != rel_path]
        self.entries.append({"url": normalise(url), "path": rel_path, "sha256": sha256})
        write_atomic(self.path, json.dumps(self.entries, indent=1))
