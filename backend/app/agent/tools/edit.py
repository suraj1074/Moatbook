"""Writing the documents the AI is allowed to write: exact-text edits and whole-document writes.

The model may write only thesis.md, tracking.md, financials/custom-ratios.md and anything under research/ (its
rough-work folder). Whether thesis.md and tracking.md may be written yet (the user has to approve first) is a rule in
the prompt, not something this code checks. financials/screener.md is raw data written by the refresh tool, so it is
protected, and sources/ holds original documents and is read-only.
"""
from __future__ import annotations

import difflib
from pathlib import Path
from typing import Any

from app.agent.tools.base import EditResult, Tool, ToolContext, ToolError, tool_spec
from app.config import Settings
from app.workspace import Workspace, WorkspaceError, write_atomic

# Files directly in a stock folder that the model may write, besides anything under research/.
WRITABLE_FILES = {"thesis.md", "tracking.md", "financials/custom-ratios.md"}
RESEARCH_DIR = "research"
PROTECTED = {
    "financials/screener.md": "financials/screener.md is raw Screener data written by refresh_financials. Put derived numbers in financials/custom-ratios.md.",
}


# ------------------------------------------------------------------------------------ what may be written


def editable_path(ws: Workspace, path: str) -> tuple[Path, str]:
    """(absolute path, workspace-relative path) of a markdown file the model may write, or a ToolError."""
    try:
        p = ws.resolve(path, must_exist=False)
        rel = ws.rel(p)
    except WorkspaceError as exc:
        raise ToolError(exc.message) from exc
    parts = rel.split("/")
    if len(parts) < 3 or len(parts) > 6 or parts[0] != "stocks" or ws.valid_stock(parts[1]) is None:
        raise ToolError("You can only edit files inside an existing stock folder: stocks/<SYMBOL>/...")
    inner = "/".join(parts[2:])
    if inner in PROTECTED:
        raise ToolError(PROTECTED[inner])
    if not rel.lower().endswith(".md"):
        raise ToolError("Only markdown (.md) files can be edited.")
    if parts[2] == "sources":
        raise ToolError("sources/ holds original documents and is never edited.")
    if inner not in WRITABLE_FILES and parts[2] != RESEARCH_DIR:
        raise ToolError(
            "You may write thesis.md, tracking.md, financials/custom-ratios.md and files under research/. "
            "Put any other notes in research/."
        )
    if p.exists() and not p.is_file():
        raise ToolError(f"Not a file: {rel}")
    return p, rel


# ------------------------------------------------------------------------------------------ doing it


def make_diff(rel: str, before: str, after: str, max_lines: int) -> tuple[str, int, int]:
    lines = list(difflib.unified_diff(
        before.splitlines(), after.splitlines(), fromfile=f"a/{rel}", tofile=f"b/{rel}", lineterm="", n=2,
    ))
    adds = sum(1 for l in lines if l.startswith("+") and not l.startswith("+++"))
    dels = sum(1 for l in lines if l.startswith("-") and not l.startswith("---"))
    if len(lines) > max_lines:
        lines = lines[:max_lines] + [f"... diff truncated ({len(lines) - max_lines} more lines)"]
    return "\n".join(lines), adds, dels


def apply_text_edits(content: str | None, edits: list, max_chars: int) -> str:
    """Apply every edit in order, or raise and change nothing. `content` is None when the file does not exist yet."""
    if not isinstance(edits, list) or not edits:
        raise ToolError("edits must be a non-empty list of {old_text, new_text}.")
    text = content
    for i, e in enumerate(edits, 1):
        if not isinstance(e, dict) or not isinstance(e.get("old_text"), str) or not isinstance(e.get("new_text"), str):
            raise ToolError(f"Edit {i}: each edit needs string fields old_text and new_text.")
        old, new = e["old_text"], e["new_text"]
        if text is None:
            if old:
                raise ToolError(f"Edit {i}: the file does not exist yet; use an empty old_text to create it.")
            text = new
        elif old == "":
            text = text + ("" if text.endswith("\n") or not text else "\n") + new
        else:
            count = text.count(old)
            if count == 0:
                raise ToolError(
                    f"Edit {i}: old_text was not found. Read the file again and copy the text exactly, including spacing."
                )
            if count > 1:
                raise ToolError(f"Edit {i}: old_text matches {count} places. Include more surrounding text so it matches once.")
            text = text.replace(old, new, 1)
    assert text is not None
    if len(text) > max_chars:
        raise ToolError(f"The file would exceed {max_chars:,} characters.")
    return text


def edit_file(ws: Workspace, settings: Settings, path: str, edits: list, summary: str = "") -> EditResult:
    p, rel = editable_path(ws, path)
    before = p.read_text(encoding="utf-8", errors="replace") if p.exists() else None
    after = apply_text_edits(before, edits, settings.edit_max_file_chars)
    if after == (before or ""):
        raise ToolError("The edit changes nothing.")
    write_atomic(p, after)
    diff, adds, dels = make_diff(rel, before or "", after, settings.edit_max_diff_lines)
    return EditResult(rel, (summary or "").strip(), diff, adds, dels, created=before is None)


def write_document(ws: Workspace, settings: Settings, path: str, content: str, summary: str = "") -> EditResult:
    """Write the COMPLETE content of a markdown file (create or replace)."""
    p, rel = editable_path(ws, path)
    if not (content or "").strip():
        raise ToolError("content is empty. Write the complete document.")
    if len(content) > settings.edit_max_file_chars:
        raise ToolError(f"The file would exceed {settings.edit_max_file_chars:,} characters.")
    before = p.read_text(encoding="utf-8", errors="replace") if p.exists() else None
    after = content.strip() + "\n"
    if after == before:
        raise ToolError("The file already has exactly this content.")
    write_atomic(p, after)
    diff, adds, dels = make_diff(rel, before or "", after, settings.edit_max_diff_lines)
    return EditResult(rel, (summary or "").strip(), diff, adds, dels, created=before is None)


# --------------------------------------------------------------------------------------------- the tools


def _reported(ctx: ToolContext, result: EditResult, verb: str) -> str:
    ctx.edits.append(result)
    return (
        f"{verb} {result.path} (+{result.additions} -{result.deletions}). "
        "The user sees the diff in the chat, so do not repeat it; say briefly what you changed."
    )


class EditFile(Tool):
    name = "edit_file"

    def spec(self, settings: Settings) -> dict:
        return tool_spec(
            self.name,
            "Make exact-text edits to a markdown file you may write: financials/custom-ratios.md or any file under research/ (research/ is your rough-work folder, so notes, analysis and drafts go there). "
            "It is written immediately and the user sees the diff. Each edit replaces old_text, which must match exactly once and be "
            "copied verbatim from the file, with new_text. An empty old_text appends to the end, or creates the file if it does not "
            "exist. Put all changes to one file in a single call. Never use it on thesis.md or tracking.md: those are always written whole with write_file. "
            "Not for financials/screener.md (use refresh_financials).",
            {
                "path": {"type": "string", "description": "e.g. stocks/POLYCAB/research/first-look-2026-12-27.md"},
                "edits": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"old_text": {"type": "string"}, "new_text": {"type": "string"}},
                        "required": ["old_text", "new_text"],
                    },
                },
                "summary": {"type": "string", "description": "One line: what changed and why."},
            },
            ["path", "edits"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        result = edit_file(ctx.ws, ctx.settings, **args)
        return _reported(ctx, result, "Created" if result.created else "Edited")


class WriteFile(Tool):
    name = "write_file"

    def spec(self, settings: Settings) -> dict:
        return tool_spec(
            self.name,
            "Write the COMPLETE content of a markdown file you may write (thesis.md, tracking.md, financials/custom-ratios.md, or a file under research/), creating it or replacing it. Use this for thesis.md and tracking.md, "
            "which are always rewritten as whole documents, never in fragments. For those two files only after the user has seen your assessment and "
            "approved (see the system prompt). The user sees the diff of what you wrote afterwards.",
            {
                "path": {"type": "string", "description": "e.g. stocks/POLYCAB/thesis.md"},
                "content": {"type": "string", "description": "The complete new content of the file."},
                "summary": {"type": "string", "description": "One line: what changed and why."},
            },
            ["path", "content"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return self._write(ctx, **args)

    @staticmethod
    def _write(ctx: ToolContext, path: str, content: str, summary: str = "", **_ignored: Any) -> str:
        """Extra fields the model adds are ignored; a whole document is too costly to lose to a stray key."""
        result = write_document(ctx.ws, ctx.settings, path, content, summary)
        return _reported(ctx, result, "Created" if result.created else "Replaced")
