"""Turns a chat request into the messages sent to the model."""
from __future__ import annotations

import datetime as dt

from app.agent.commands import expand_command
from app.schemas import ChatMessage, ChatRequest, Chip
from app.workspace import Workspace, WorkspaceError, file_kind

MAX_CONTEXT_FILE_CHARS = 14_000
MAX_OPEN_FILE_CHARS = 20_000
MAX_LISTED_FILES = 80
HISTORY_CHAR_BUDGET = 120_000   # about 30k tokens of earlier conversation; older messages are dropped first


def normalize_history(messages: list[ChatMessage]) -> list[ChatMessage]:
    """Bedrock needs strictly alternating roles that start with 'user'. Drop empty turns
    (e.g. an assistant reply that failed) and merge consecutive same-role turns."""
    out: list[ChatMessage] = []
    for m in messages:
        if not m.text.strip() and not m.chips:
            continue
        if not out and m.role != "user":
            continue
        if out and out[-1].role == m.role:
            prev = out[-1]
            out[-1] = ChatMessage(role=m.role, text=f"{prev.text}\n\n{m.text}".strip(), chips=prev.chips + m.chips)
        else:
            out.append(m)
    return out


def fit_budget(history: list[ChatMessage], budget: int = HISTORY_CHAR_BUDGET) -> list[ChatMessage]:
    """Drop the oldest messages while the conversation is over budget (the newest message always stays),
    and make sure what is left still starts with a user message."""
    def size(m: ChatMessage) -> int:
        return len(m.text) + sum(len(c.text) for c in m.chips)

    kept = list(history)
    while len(kept) > 1 and sum(size(m) for m in kept) > budget:
        kept.pop(0)
    while kept and kept[0].role != "user":
        kept.pop(0)
    return kept


def _render_chips(chips: list[Chip]) -> str:
    parts = []
    for c in chips:
        if c.start_line:
            loc = f' lines="{c.start_line}-{c.end_line or c.start_line}"'
        elif c.page:
            loc = f' page="{c.page}-{c.end_page}"' if c.end_page and c.end_page != c.page else f' page="{c.page}"'
        else:
            loc = ""
        question = f"\n<question>{c.question.strip()}</question>" if c.question and c.question.strip() else ""
        parts.append(f'<quote file="{c.file}"{loc}>\n{c.text}\n</quote>{question}')
    return "<quoted_selections>\n" + "\n".join(parts) + "\n</quoted_selections>"


def _read(ws: Workspace, rel: str, limit: int) -> str | None:
    try:
        text, truncated = ws.read_text(rel)
    except WorkspaceError:
        return None
    return text[:limit] + ("\n[truncated]" if truncated or len(text) > limit else "")


def build_context_block(ws: Workspace, stock: str | None, open_file: str | None) -> str:
    lines = ["<context>", f"Today: {dt.date.today().isoformat()}"]
    stock = ws.valid_stock(stock)
    lines.append(f"Active stock: {stock or 'none selected'}")

    open_kind = None
    if open_file:
        try:
            ws.resolve(open_file)
            open_kind = file_kind(open_file)
            lines.append(f"Open file in the viewer: {open_file} ({open_kind})")
        except WorkspaceError:
            open_file = None

    if stock:
        listing = []
        for p in sorted((ws.root / "stocks" / stock).rglob("*")):
            if p.is_file() and not any(part.startswith(".") for part in p.relative_to(ws.root).parts):
                listing.append(ws.rel(p))
        listing.sort(key=lambda f: (f.count("/") > 2, f))
        shown = listing[:MAX_LISTED_FILES]
        lines.append(f"Files for {stock}:")
        lines.extend(f"- {f}" for f in shown)
        if len(listing) > len(shown):
            lines.append(f"- ... and {len(listing) - len(shown)} more (use list_files)")
    lines.append("</context>")

    blocks = ["\n".join(lines)]
    if stock:
        for name in ("thesis.md", "tracking.md"):
            rel = f"stocks/{stock}/{name}"
            if rel == open_file:
                continue
            text = _read(ws, rel, MAX_CONTEXT_FILE_CHARS)
            if text:
                blocks.append(f'<file path="{rel}">\n{text}\n</file>')
    if open_file and open_kind in {"markdown", "text", "csv", "json"}:
        text = _read(ws, open_file, MAX_OPEN_FILE_CHARS)
        if text:
            blocks.append(f'<file path="{open_file}" note="currently open in the viewer">\n{text}\n</file>')
    return "\n\n".join(blocks)


def build_messages(ws: Workspace, req: ChatRequest) -> list[dict]:
    # Only the newest message is expanded: an earlier /first-look or /reassess stays as typed, because its result is
    # already in the replies that followed it. Re-expanding every old command would resend pages of instructions.
    expanded = list(req.messages)
    if expanded and expanded[-1].role == "user":
        expanded[-1] = expanded[-1].model_copy(update={"text": expand_command(expanded[-1].text)})
    history = fit_budget(normalize_history(expanded))
    if not history or history[-1].role != "user":
        raise ValueError("The last message must be from the user.")
    out: list[dict] = []
    for i, m in enumerate(history):
        text = m.text
        if m.chips:
            text = f"{_render_chips(m.chips)}\n\n{text}".strip()
        if i == len(history) - 1:
            ctx = build_context_block(ws, req.context.stock, req.context.open_file)
            text = f"{ctx}\n\n{text}"
        out.append({"role": m.role, "content": [{"text": text}]})
    return out
