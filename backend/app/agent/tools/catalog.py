"""The tools the model has. To add a tool, write it in its own module and add one line here."""
from __future__ import annotations

from app.agent.tools.base import Tool, ToolContext
from app.agent.tools.edit import ArchiveThesis, EditFile, WriteFile
from app.agent.tools.files import ListFiles, ReadFile
from app.agent.tools.pdf import ReadPdfPages
from app.agent.tools.search import SearchInFile


def static_tools() -> list[Tool]:
    """Tools that are always there."""
    return [
        ListFiles(),
        ReadFile(),
        ReadPdfPages(),
        SearchInFile(),
        EditFile(),
        WriteFile(),
        ArchiveThesis(),
    ]


def build_tools(ctx: ToolContext) -> list[Tool]:
    return static_tools()
