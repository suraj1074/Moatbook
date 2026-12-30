"""Downloading original documents (annual reports, transcripts, presentations, credit ratings) into sources/."""
from __future__ import annotations

import io
from typing import Any

from app.agent.tools.base import Tool, ToolContext, ToolError, tool_spec
from app.agent.tools.pdf import pdf_pages
from app.config import Settings
from app.downloader import KINDS, DownloadError, Fetched, build_filename
from app.html_text import html_to_markdown
from app.source_index import SourceIndex, fingerprint, normalise
from app.workspace import WorkspaceError

MIN_PAGE_CHARS = 200   # a web page with less text than this has nothing to read (it may need JavaScript or a login)


class DownloadDocument(Tool):
    name = "download_document"

    def spec(self, settings: Settings) -> dict:
        return tool_spec(
            self.name,
            "Download a document (annual report, earnings-call transcript, presentation, filing, credit rating) from BSE, NSE, Screener or a credit "
            "rating agency into the right sources/ subfolder of the stock, chosen from kind. A credit rating may be a PDF or a web page "
            "(a web page is saved as readable text); everything else is a PDF. Use only a URL returned by get_document_list or "
            f"get_company_announcements, or one the user gave you. At most {settings.max_downloads_per_turn} downloads per user message; "
            "if more are needed, tell the user and ask whether to continue. A document already in the workspace is not downloaded "
            "again, even under another name. If a download fails, say which document "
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

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return self._download(ctx, **args)

    def _download(self, ctx: ToolContext, url: str, stock: str, kind: str, label: str = "") -> str:
        ws = ctx.ws
        if kind not in KINDS:
            raise ToolError(f"kind must be one of {sorted(KINDS)}")
        symbol = ws.valid_stock((stock or "").strip().upper())
        if symbol is None:
            raise ToolError(
                f"There is no stock folder '{stock}'. Ask the user to add it with + in the Stocks panel, then retry."
            )
        index = SourceIndex(ws, symbol)
        url = normalise(url or "")
        earlier = index.by_url(url)
        if earlier:
            return f"Already in the workspace: {earlier} (saved from this link before). No download needed."
        self._check_allowed(ctx, url)
        fetched = self._fetch(ctx, url, kind)
        with fetched:
            sha256, size = fingerprint(fetched.file)
            same = index.by_content(sha256, size)
            if same:
                return f"Already in the workspace: {same} (same content). No download needed."
            if fetched.kind == "html":
                saved, note = self._save_page(ctx, symbol, kind, label, fetched)
            else:
                saved, note = self._save_pdf(ctx, symbol, kind, label, fetched)
        index.add(url, saved, sha256)
        ctx.changed.append(saved)
        return f"Saved {saved} {note} Read it with search_in_file or read_file."

    @staticmethod
    def _check_allowed(ctx: ToolContext, url: str) -> None:
        if url not in {normalise(u) for u in ctx.seen_urls}:
            raise ToolError(
                "That URL did not come from a data tool result or the user. "
                "Get document links from get_document_list or get_company_announcements first."
            )
        if ctx.downloads >= ctx.settings.max_downloads_per_turn:
            raise ToolError(
                f"Download limit for this question reached ({ctx.settings.max_downloads_per_turn}). "
                "Tell the user which documents are still missing and ask if you should continue."
            )

    @staticmethod
    def _fetch(ctx: ToolContext, url: str, kind: str) -> Fetched:
        ctx.downloads += 1
        try:
            return ctx.fetch(url, ctx.settings.max_download_mb * 1024 * 1024, KINDS[kind].allow_html)
        except DownloadError as exc:
            raise ToolError(f"Download failed: {exc}") from exc

    @staticmethod
    def _save_pdf(ctx: ToolContext, symbol: str, kind: str, label: str, fetched: Fetched) -> tuple[str, str]:
        ws, settings = ctx.ws, ctx.settings
        max_bytes = settings.max_download_mb * 1024 * 1024
        try:
            saved = ws.save_upload(f"stocks/{symbol}/{KINDS[kind].folder}", build_filename(symbol, kind, label), fetched.file, max_bytes)
        except WorkspaceError as exc:
            raise ToolError(f"Could not save the file: {exc.message}") from exc
        path = ws.resolve(saved)
        try:
            pages = pdf_pages(path, settings.pdf_cache_size)
        except ToolError:
            path.unlink(missing_ok=True)
            raise ToolError("The downloaded file is not a readable PDF, so it was discarded. Ask the user to upload it.")
        scanned = " It has almost no extractable text (scanned?)." if sum(len(p) for p in pages) <= 200 else ""
        return saved, f"({path.stat().st_size // 1024} KB, {len(pages)} pages).{scanned}"

    @staticmethod
    def _save_page(ctx: ToolContext, symbol: str, kind: str, label: str, fetched: Fetched) -> tuple[str, str]:
        ws, settings = ctx.ws, ctx.settings
        text = html_to_markdown(fetched.file.read(), fetched.url)
        if len(text) < MIN_PAGE_CHARS:
            raise ToolError(
                "The page has almost no readable text (it may need JavaScript or a login), so it was not saved. "
                "Ask the user to download the report and upload it."
            )
        try:
            saved = ws.save_upload(
                f"stocks/{symbol}/{KINDS[kind].folder}", build_filename(symbol, kind, label, "md"),
                io.BytesIO(text.encode("utf-8")), settings.max_download_mb * 1024 * 1024,
            )
        except WorkspaceError as exc:
            raise ToolError(f"Could not save the file: {exc.message}") from exc
        return saved, f"(web page saved as text, {len(text):,} characters)."
