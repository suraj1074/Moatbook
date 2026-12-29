"""Writing to the workspace on the model's behalf: exact-text edits, whole-document writes, and a thesis archive copy.

The model may write only: thesis.md, tracking.md, financials/custom-ratios.md, and anything under research/ (its
rough-work folder). Whether thesis.md and tracking.md may be written yet (the user has to approve first) is a rule in
the prompt, not something this code checks. financials/screener.md is raw data written by the refresh tool, so it is
protected, and sources/ and archived_thesis/ are read-only.
"""
from __future__ import annotations

import difflib
from dataclasses import dataclass
from pathlib import Path

from app.config import Settings
from app.workspace import Workspace, WorkspaceError, write_atomic

ARCHIVE_DIR = "archived_thesis"
# Files directly in a stock folder that the model may write, besides anything under research/.
WRITABLE_FILES = {"thesis.md", "tracking.md", "financials/custom-ratios.md"}
RESEARCH_DIR = "research"

PROTECTED = {
    "financials/screener.md": "financials/screener.md is raw Screener data written by refresh_financials. Put derived numbers in financials/custom-ratios.md.",
}


class EditError(Exception):
    """A problem the model should see and correct (text not found, path not allowed, ...)."""


@dataclass
class EditResult:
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


# ---------------------------------------------------------------- paths
def editable_path(ws: Workspace, path: str) -> tuple[Path, str, str]:
    """(absolute path, workspace-relative path, stock symbol) for a markdown file the model may write."""
    try:
        p = ws.resolve(path, must_exist=False)
        rel = ws.rel(p)
    except WorkspaceError as exc:
        raise EditError(exc.message) from exc
    parts = rel.split("/")
    if len(parts) < 3 or len(parts) > 6 or parts[0] != "stocks" or ws.valid_stock(parts[1]) is None:
        raise EditError("You can only edit files inside an existing stock folder: stocks/<SYMBOL>/...")
    inner = "/".join(parts[2:])
    if inner in PROTECTED:
        raise EditError(PROTECTED[inner])
    if not rel.lower().endswith(".md"):
        raise EditError("Only markdown (.md) files can be edited.")
    if parts[2] == ARCHIVE_DIR:
        raise EditError("Archived thesis versions are read-only.")
    if parts[2] == "sources":
        raise EditError("sources/ holds original documents and is never edited.")
    if inner not in WRITABLE_FILES and parts[2] != RESEARCH_DIR:
        raise EditError(
            "You may write thesis.md, tracking.md, financials/custom-ratios.md and files under research/. "
            "Put any other notes in research/."
        )
    if p.exists() and not p.is_file():
        raise EditError(f"Not a file: {rel}")
    return p, rel, parts[1]


def make_diff(rel: str, before: str, after: str, max_lines: int) -> tuple[str, int, int]:
    lines = list(difflib.unified_diff(
        before.splitlines(), after.splitlines(), fromfile=f"a/{rel}", tofile=f"b/{rel}", lineterm="", n=2,
    ))
    adds = sum(1 for l in lines if l.startswith("+") and not l.startswith("+++"))
    dels = sum(1 for l in lines if l.startswith("-") and not l.startswith("---"))
    if len(lines) > max_lines:
        lines = lines[:max_lines] + [f"... diff truncated ({len(lines) - max_lines} more lines)"]
    return "\n".join(lines), adds, dels


# ---------------------------------------------------------------- text edits
def apply_text_edits(content: str | None, edits: list, max_chars: int) -> str:
    if not isinstance(edits, list) or not edits:
        raise EditError("edits must be a non-empty list of {old_text, new_text}.")
    text = content
    for i, e in enumerate(edits, 1):
        if not isinstance(e, dict) or not isinstance(e.get("old_text"), str) or not isinstance(e.get("new_text"), str):
            raise EditError(f"Edit {i}: each edit needs string fields old_text and new_text.")
        old, new = e["old_text"], e["new_text"]
        if text is None:
            if old:
                raise EditError(f"Edit {i}: the file does not exist yet; use an empty old_text to create it.")
            text = new
        elif old == "":
            text = text + ("" if text.endswith("\n") or not text else "\n") + new
        else:
            count = text.count(old)
            if count == 0:
                raise EditError(
                    f"Edit {i}: old_text was not found. Read the file again and copy the text exactly, including spacing."
                )
            if count > 1:
                raise EditError(f"Edit {i}: old_text matches {count} places. Include more surrounding text so it matches once.")
            text = text.replace(old, new, 1)
    assert text is not None
    if len(text) > max_chars:
        raise EditError(f"The file would exceed {max_chars:,} characters.")
    return text


def edit_file(ws: Workspace, settings: Settings, path: str, edits: list, summary: str = "") -> EditResult:
    p, rel, _stock = editable_path(ws, path)
    before = p.read_text(encoding="utf-8", errors="replace") if p.exists() else None
    after = apply_text_edits(before, edits, settings.edit_max_file_chars)
    if after == (before or ""):
        raise EditError("The edit changes nothing.")
    write_atomic(p, after)
    diff, adds, dels = make_diff(rel, before or "", after, settings.edit_max_diff_lines)
    return EditResult(rel, (summary or "").strip(), diff, adds, dels, created=before is None)


def write_document(ws: Workspace, settings: Settings, path: str, content: str, summary: str = "") -> EditResult:
    """Write the COMPLETE content of a markdown file (create or replace)."""
    p, rel, _stock = editable_path(ws, path)
    if not (content or "").strip():
        raise EditError("content is empty. Write the complete document.")
    if len(content) > settings.edit_max_file_chars:
        raise EditError(f"The file would exceed {settings.edit_max_file_chars:,} characters.")
    before = p.read_text(encoding="utf-8", errors="replace") if p.exists() else None
    after = content.strip() + "\n"
    if after == before:
        raise EditError("The file already has exactly this content.")
    write_atomic(p, after)
    diff, adds, dels = make_diff(rel, before or "", after, settings.edit_max_diff_lines)
    return EditResult(rel, (summary or "").strip(), diff, adds, dels, created=before is None)


def archive_thesis(ws: Workspace, stock: str, today: str | None = None) -> str:
    """Copy the current thesis.md to archived_thesis/thesis-<date>.md (created on first use). Returns the new path."""
    import datetime as dt

    symbol = ws.valid_stock((stock or "").strip().upper())
    if symbol is None:
        raise EditError(f"There is no stock folder '{stock}'.")
    base = ws.root / "stocks" / symbol
    thesis = base / "thesis.md"
    if not thesis.is_file():
        raise EditError("There is no thesis.md to archive.")
    today = today or dt.date.today().isoformat()
    n, name = 1, f"thesis-{today}.md"
    while (base / ARCHIVE_DIR / name).exists():
        n += 1
        name = f"thesis-{today}-{n}.md"
    target = base / ARCHIVE_DIR / name
    write_atomic(target, thesis.read_text(encoding="utf-8", errors="replace"))
    return ws.rel(target)
