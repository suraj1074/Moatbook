"""Downloading original documents (annual reports, transcripts, presentations) into sources/."""
from __future__ import annotations

from typing import Any

from app.agent.tools.base import Tool, ToolContext, ToolError, tool_spec
from app.agent.tools.pdf import pdf_pages
from app.config import Settings
from app.downloader import KINDS, DownloadError, build_filename
from app.workspace import WorkspaceError


class DownloadDocument(Tool):
    name = "download_document"

    def spec(self, settings: Settings) -> dict:
        return tool_spec(
            self.name,
            "Download a PDF (annual report, earnings-call transcript, presentation, filing) from BSE/NSE/Screener "
            "into the right sources/ subfolder of the stock (annual-reports, concalls, presentations, announcements, other), chosen from kind. Use only a URL returned by get_document_list or get_company_announcements, "
            f"or one the user gave you. At most {settings.max_downloads_per_turn} downloads per user message; "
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

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return self._download(ctx, **args)

    def _download(self, ctx: ToolContext, url: str, stock: str, kind: str, label: str = "") -> str:
        ws, settings = ctx.ws, ctx.settings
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
        if url not in ctx.seen_urls:
            raise ToolError(
                "That URL did not come from a data tool result or the user. "
                "Get document links from get_document_list or get_company_announcements first."
            )
        if ctx.downloads >= settings.max_downloads_per_turn:
            raise ToolError(
                f"Download limit for this question reached ({settings.max_downloads_per_turn}). "
                "Tell the user which documents are still missing and ask if you should continue."
            )
        ctx.downloads += 1
        max_bytes = settings.max_download_mb * 1024 * 1024
        try:
            with ctx.fetch(url, max_bytes) as fh:
                saved = ws.save_upload(rel_dir, name, fh, max_bytes)
        except DownloadError as exc:
            raise ToolError(f"Download failed: {exc}") from exc
        except WorkspaceError as exc:
            raise ToolError(f"Could not save the file: {exc.message}") from exc
        path = ws.resolve(saved)
        try:
            pages = pdf_pages(path, settings.pdf_cache_size)
        except ToolError:
            path.unlink(missing_ok=True)
            raise ToolError("The downloaded file is not a readable PDF, so it was discarded. Ask the user to upload it.")
        ctx.changed.append(saved)
        text_chars = sum(len(p) for p in pages)
        note = "" if text_chars > 200 else " It has almost no extractable text (scanned?)."
        return f"Saved {saved} ({path.stat().st_size // 1024} KB, {len(pages)} pages).{note} Read it with search_in_file or read_pdf_pages."
