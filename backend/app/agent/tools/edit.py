"""Writing the documents the AI is allowed to write. The rules about which paths are allowed live in app/edits.py."""
from __future__ import annotations

from typing import Any

from app.agent.tools.base import Tool, ToolContext, ToolError, tool_spec
from app.config import Settings
from app.edits import EditError, EditResult, archive_thesis, edit_file, write_document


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
        try:
            result = edit_file(ctx.ws, ctx.settings, **args)
        except EditError as exc:
            raise ToolError(str(exc)) from exc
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
        try:
            result = write_document(ctx.ws, ctx.settings, path, content, summary)
        except EditError as exc:
            raise ToolError(str(exc)) from exc
        return _reported(ctx, result, "Created" if result.created else "Replaced")


class ArchiveThesis(Tool):
    name = "archive_thesis"

    def spec(self, settings: Settings) -> dict:
        return tool_spec(
            self.name,
            "Copy the current thesis.md into archived_thesis/ (an exact copy, created if needed). Call it before writing a new thesis version, "
            "so the old one is kept.",
            {"stock": {"type": "string"}},
            ["stock"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        try:
            path = archive_thesis(ctx.ws, **args)
        except EditError as exc:
            raise ToolError(str(exc)) from exc
        ctx.changed.append(path)
        return f"Copied the current thesis to {path}. Now write the new thesis.md."
