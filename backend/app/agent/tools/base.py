"""What every tool the model can call has in common.

A tool is a small object: a name, the schema the model sees (`spec`), and what it does (`run`). To add one, write the
class in its own module and add it to catalog.py. Nothing else needs to know about it.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.config import Settings
from app.downloader import Fetched, fetch_document
from app.mcp_bridge import McpBridge
from app.workspace import Workspace, WorkspaceError

FetchFn = Callable[[str, int, bool], Fetched]   # (url, max bytes, accept a web page too) -> the document
URL_RE = re.compile(r"https://[^\s\"'<>\\)\]]+")


class ToolError(Exception):
    """A problem the model should see and work around (bad path, wrong file type, ...)."""


@dataclass
class EditResult:
    """A change the AI made to a document. The UI shows it to the user as a diff."""

    path: str
    summary: str
    diff: str
    additions: int
    deletions: int
    created: bool = False

    def event(self) -> dict:
        return {
            "type": "file_edited", "path": self.path, "summary": self.summary, "diff": self.diff,
            "additions": self.additions, "deletions": self.deletions, "created": self.created,
        }


class ToolContext:
    """Everything a tool may use while serving one chat message, and where it reports what it changed.

    One is made per message, so the counters (`downloads`) start again each time.
    """

    def __init__(
        self,
        ws: Workspace,
        settings: Settings,
        mcp: McpBridge | None = None,
        fetch: FetchFn | None = None,
        user_message: str = "",
    ) -> None:
        self.ws = ws
        self.settings = settings
        self.mcp = mcp                    # the Screener data service, or None when it is switched off
        self.fetch: FetchFn = fetch or (lambda url, max_bytes, allow_html: fetch_document(url, max_bytes, settings, allow_html))   # replaced in tests
        # The only links a download may use: the ones the user typed in their message (so they can say "get this
        # report" and paste a link), plus, later, the ones found in data-service results.
        self.seen_urls: set[str] = set(URL_RE.findall(user_message))
        self.downloads = 0
        self.changed: list[str] = []      # files a tool created or changed, so the UI can refresh them
        self.edits: list[EditResult] = [] # edits to show the user as diffs


class Tool(ABC):
    name: str

    @abstractmethod
    def spec(self, settings: Settings) -> dict:
        """The description and argument schema the model sees. Limits quoted in it come from `settings`."""

    @abstractmethod
    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        """Do the work and return text for the model. Raise ToolError for a problem the model can work around."""


# ------------------------------------------------------------------------------------- helpers for tools


def tool_spec(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict:
    return {
        "toolSpec": {
            "name": name,
            "description": description,
            "inputSchema": {"json": {"type": "object", "properties": properties, "required": required}},
        }
    }


def resolve_file(ws: Workspace, path: str) -> Path:
    try:
        p = ws.resolve(path)
    except WorkspaceError as exc:
        raise ToolError(exc.message) from exc
    if not p.is_file():
        raise ToolError(f"Not a file: {path}")
    return p


def whole_number(value: Any, name: str) -> int:
    """Models sometimes send "3" or "abc" for a number. Say what is wrong instead of failing with a vague error."""
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ToolError(f"{name} must be a whole number, not {value!r}.") from None


def check_text_size(p: Path, path: str, settings: Settings) -> None:
    limit = settings.tool_max_file_mb * 1024 * 1024
    if p.stat().st_size > limit:
        raise ToolError(f"{path} is {p.stat().st_size / 1024 / 1024:.1f} MB, over the {settings.tool_max_file_mb} MB limit for reading text files.")


def clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [truncated at {limit} characters; narrow the range to see more]"
