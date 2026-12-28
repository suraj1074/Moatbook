"""Everything the model can call in one conversation turn: workspace tools, the document
downloader, and the Screener data tools served over MCP."""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import BinaryIO

from app.agent.tools import MAX_TOOL_CHARS, TOOL_SPECS, ToolError, _clip, _spec, pdf_pages, run_tool
from app.config import Settings
from app.downloader import KINDS, DownloadError, build_filename, fetch_pdf
from app.agent.prompts import topic_text, topics
from app.edits import EditError, EditResult, archive_thesis, edit_file, write_document
from app.financials import refresh as refresh_screener_data
from app.mcp_bridge import McpBridge, McpUnavailable
from app.workspace import Workspace, WorkspaceError

# Screener MCP tools offered to the model. Its portfolio and notebook tools write to its own storage
# and its document-RAG tools need a 1-6 GB ML stack; both overlap with this app and stay off.
SCREENER_TOOLS = {
    "search_company",
    "get_company_overview",
    "get_financials",
    "get_quarterly_results",
    "get_shareholding_pattern",
    "get_peer_comparison",
    "get_document_list",
    "get_company_announcements",
    "analyze_red_flags",
    "get_recent_news",
    "get_analyst_targets",
    "get_insider_trading",
    "get_bulk_deals",
    "get_relative_valuation",
    "get_moat_signals",
    "get_forward_outlook",
    "compare_to_sector",
}

URL_RE = re.compile(r"https://[^\s\"'<>\\)\]]+")

FetchFn = Callable[[str, int], BinaryIO]


class ToolSession:
    """Per-request state: which URLs the model may download, the download budget, new files."""

    def __init__(
        self,
        ws: Workspace,
        settings: Settings,
        mcp: McpBridge | None = None,
        fetch: FetchFn = fetch_pdf,
        user_text: str = "",
    ) -> None:
        self.ws, self.settings, self.mcp, self._fetch = ws, settings, mcp, fetch
        self.seen_urls: set[str] = set(URL_RE.findall(user_text))
        self.downloads = 0
        self.changed: list[str] = []
        self.edits: list[EditResult] = []

    # ----- schemas -----
    def specs(self) -> list[dict]:
        download = _spec(
            "download_document",
            "Download a PDF (annual report, earnings-call transcript, presentation, filing) from BSE/NSE/Screener "
            "into the right sources/ subfolder of the stock (annual-reports, concalls, presentations, announcements, other), chosen from kind. Use only a URL returned by get_document_list or get_company_announcements, "
            f"or one the user gave you. At most {self.settings.max_downloads_per_turn} downloads per user message; "
            "if more are needed, tell the user and ask whether to continue. If a download fails, say which document "
            "and tell the user to put it in the matching sources/ subfolder, and carry on with what you have.",
            {
                "url": {"type": "string"},
                "stock": {"type": "string", "description": "NSE symbol of an existing stock folder, e.g. POLYCAB."},
                "kind": {"type": "string", "enum": sorted(KINDS), "description": "Picks the sources/ subfolder and the file name."},
                "label": {
                    "type": "string",
                    "description": "Short label for the file name, e.g. FY26 or Q2FY27 or Oct-2026.",
                },
            },
            ["url", "stock", "kind", "label"],
        )
        edit_spec = _spec(
            "edit_file",
            "Make exact-text edits to a markdown file inside a stock folder (research notes, financials/custom-ratios.md, and similar). "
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
        refresh_spec = _spec(
            "refresh_financials",
            "Fetch the Screener data for a company and write financials/screener.md (top ratios, 8 quarters, 10 years of P&L, balance "
            "sheet, cash flows, ratios, shareholding, peers) exactly as Screener has it. The numbers are written by code, so never retype "
            "them; read the file instead. Use at the start of a first look and whenever the figures may be stale.",
            {"stock": {"type": "string", "description": "NSE symbol of an existing stock folder."}},
            ["stock"],
        )
        write_spec = _spec(
            "write_file",
            "Write the COMPLETE content of a markdown file inside a stock folder, creating it or replacing it. Use this for thesis.md and tracking.md, "
            "which are always rewritten as whole documents, never in fragments. For those two files only after the user has seen your assessment and "
            "approved (see the system prompt). The user sees the diff of what you wrote afterwards.",
            {
                "path": {"type": "string", "description": "e.g. stocks/POLYCAB/thesis.md"},
                "content": {"type": "string", "description": "The complete new content of the file."},
                "summary": {"type": "string", "description": "One line: what changed and why."},
            },
            ["path", "content"],
        )
        archive_spec = _spec(
            "archive_thesis",
            "Copy the current thesis.md into archived_thesis/ (an exact copy, created if needed). Call it before writing a new thesis version, "
            "so the old one is kept.",
            {"stock": {"type": "string"}},
            ["stock"],
        )
        names = sorted(topics())
        load_spec = _spec(
            "load_instructions",
            "Load a set of detailed instructions by name (formats, procedures). Load only what the current task needs. Available: " + ", ".join(names) + ".",
            {"name": {"type": "string", "enum": names}},
            ["name"],
        )
        mcp_specs = self.mcp.specs() if self.mcp else []
        return TOOL_SPECS + [load_spec, edit_spec, write_spec, archive_spec, refresh_spec, download] + mcp_specs

    # ----- execution -----
    def run(self, name: str, tool_input: dict) -> str:
        if name in {"download_document", "edit_file", "write_file", "archive_thesis", "refresh_financials", "load_instructions"}:
            try:
                if name == "download_document":
                    return self._download(**tool_input)
                if name == "edit_file":
                    return self._edit(**tool_input)
                if name == "refresh_financials":
                    return self._refresh(**tool_input)
                if name == "load_instructions":
                    return self._load_instructions(**tool_input)
                if name == "write_file":
                    return self._write(**tool_input)
                return self._archive(**tool_input)
            except TypeError as exc:
                raise ToolError(f"Bad arguments for {name}: {exc}") from exc
            except EditError as exc:
                raise ToolError(str(exc)) from exc
        if self.mcp is not None and name in SCREENER_TOOLS:
            return self._call_mcp(name, tool_input)
        return run_tool(self.ws, name, tool_input)

    def _edit(self, path: str, edits: list, summary: str = "", source: str = "") -> str:
        result = edit_file(self.ws, path, edits, summary, source)
        self.edits.append(result)
        verb = "Created" if result.created else "Edited"
        return (
            f"{verb} {result.path} (+{result.additions} -{result.deletions}). "
            "The user sees the diff in the chat, so do not repeat it; say briefly what you changed."
        )

    def _refresh(self, stock: str) -> str:
        symbol = self.ws.valid_stock((stock or "").strip().upper())
        if symbol is None:
            raise ToolError(f"There is no stock folder '{stock}'. Ask the user to add the company first.")
        if self.mcp is None:
            raise ToolError("The data service is switched off, so financials cannot be refreshed.")

        def call(name: str, args: dict) -> dict:
            try:
                text, is_error = self.mcp.call(name, args, timeout=60)  # type: ignore[union-attr]
            except McpUnavailable as exc:
                raise ValueError(str(exc)) from exc
            payload = json.loads(text)
            if is_error or payload.get("status") == "error":
                raise ValueError(str(payload.get("reason") or "data tool error")[:100])
            return payload.get("data") or {}

        result = refresh_screener_data(self.ws, call, symbol)
        if not result.fetched:
            raise ToolError(f"Nothing could be fetched from Screener ({'; '.join(result.failed.values())[:200]}). Try again later.")
        self.changed.append(result.path)
        return result.summary() + " Read it with read_file or search_in_file. The figures are Screener's; do not retype them."

    def _load_instructions(self, name: str) -> str:
        try:
            return topic_text(name)
        except KeyError:
            raise ToolError(f"No instructions named '{name}'. Available: {', '.join(sorted(topics()))}.") from None

    def _write(self, path: str, content: str, summary: str = "", **_ignored) -> str:
        result = write_document(self.ws, path, content, summary)
        self.edits.append(result)
        verb = "Created" if result.created else "Replaced"
        return (
            f"{verb} {result.path} (+{result.additions} -{result.deletions}). "
            "The user sees the diff in the chat, so do not repeat it; say briefly what you changed."
        )

    def _archive(self, stock: str) -> str:
        path = archive_thesis(self.ws, stock)
        self.changed.append(path)
        return f"Copied the current thesis to {path}. Now write the new thesis.md."

    def _call_mcp(self, name: str, tool_input: dict) -> str:
        assert self.mcp is not None
        try:
            text, is_error = self.mcp.call(name, tool_input)
        except McpUnavailable as exc:
            raise ToolError(str(exc)) from exc
        failed = is_error
        try:
            failed = failed or json.loads(text).get("status") == "error"
        except (ValueError, AttributeError):
            pass
        if failed:
            raise ToolError(_clip(text or f"{name} failed", 4000))
        self.seen_urls.update(URL_RE.findall(text))
        return _clip(text, MAX_TOOL_CHARS)

    def _download(self, url: str, stock: str, kind: str, label: str = "") -> str:
        ws, settings = self.ws, self.settings
        if kind not in KINDS:
            raise ToolError(f"kind must be one of {sorted(KINDS)}")
        symbol = ws.valid_stock((stock or "").strip().upper())
        if symbol is None:
            raise ToolError(
                f"There is no stock folder '{stock}'. Ask the user to add it with + in the Stocks panel, then retry."
            )
        folder = KINDS[kind][0]
        rel_dir = f"stocks/{symbol}/{folder}"
        name = build_filename(symbol, kind, label)
        if (ws.root / rel_dir / name).exists():
            return f"Already in the workspace: {rel_dir}/{name}. No download needed."

        url = (url or "").strip()
        if url not in self.seen_urls:
            raise ToolError(
                "That URL did not come from a data tool result or the user. "
                "Get document links from get_document_list or get_company_announcements first."
            )
        if self.downloads >= settings.max_downloads_per_turn:
            raise ToolError(
                f"Download limit for this question reached ({settings.max_downloads_per_turn}). "
                "Tell the user which documents are still missing and ask if you should continue."
            )
        self.downloads += 1

        max_bytes = settings.max_download_mb * 1024 * 1024
        try:
            with self._fetch(url, max_bytes) as fh:
                saved = ws.save_upload(rel_dir, name, fh, max_bytes)
        except DownloadError as exc:
            raise ToolError(f"Download failed: {exc}") from exc
        except WorkspaceError as exc:
            raise ToolError(f"Could not save the file: {exc.message}") from exc

        path = ws.resolve(saved)
        try:
            pages = pdf_pages(path)
        except ToolError:
            path.unlink(missing_ok=True)
            raise ToolError("The downloaded file is not a readable PDF, so it was discarded. Ask the user to upload it.")
        self.changed.append(saved)
        text_chars = sum(len(p) for p in pages)
        note = "" if text_chars > 200 else " It has almost no extractable text (scanned?)."
        return f"Saved {saved} ({path.stat().st_size // 1024} KB, {len(pages)} pages).{note} Read it with search_in_file or read_pdf_pages."
