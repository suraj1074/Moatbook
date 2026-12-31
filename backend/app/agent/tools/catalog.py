"""The tools the model has. To add a tool, write it in its own module and add one line here."""
from __future__ import annotations

from app.agent.tools.base import Tool, ToolContext
from app.agent.tools.documents import DownloadDocument
from app.agent.tools.edit import EditFile, WriteFile
from app.agent.tools.files import ListFiles, ReadFile
from app.agent.tools.financials import RefreshFinancials
from app.agent.tools.peers import AddPeer
from app.agent.tools.skill import LoadSkill
from app.agent.tools.screener import mcp_tools
from app.agent.tools.ratios import CalculateRatios, SaveCustomRatios
from app.agent.tools.search import SearchDocuments, SearchInFile


def static_tools() -> list[Tool]:
    """Tools that are always there."""
    return [
        ListFiles(),
        ReadFile(),
        SearchDocuments(),
        SearchInFile(),
        CalculateRatios(),
        SaveCustomRatios(),
        LoadSkill(),
        EditFile(),
        WriteFile(),
        RefreshFinancials(),
        DownloadDocument(),
        AddPeer(),
    ]


def build_tools(ctx: ToolContext) -> list[Tool]:
    """The static tools, plus the data service's tools when it is running."""
    return static_tools() + (mcp_tools(ctx.mcp) if ctx.mcp else [])
