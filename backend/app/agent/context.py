"""Turns a chat request into the messages sent to the model."""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from app.agent.commands import expand_command
from app.config import Settings
from app.schemas import ChatMessage, ChatRequest, Chip
from app.workspace import Workspace, WorkspaceError, file_kind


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


def fit_budget(history: list[ChatMessage], budget: int) -> list[ChatMessage]:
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


def _file_listing(ws: Workspace, stock: str, settings: Settings) -> list[str]:
    """The lines that list the stock's files (top-level ones first), capped at context_max_listed_files."""
    files = [
        ws.rel(p) for p in sorted((ws.root / "stocks" / stock).rglob("*"))
        if p.is_file() and not any(part.startswith(".") for part in p.relative_to(ws.root).parts)
    ]
    files.sort(key=lambda f: (f.count("/") > 2, f))
    shown = files[: settings.context_max_listed_files]
    lines = [f"Files for {stock}:", *(f"- {f}" for f in shown)]
    if len(files) > len(shown):
        lines.append(f"- ... and {len(files) - len(shown)} more (use list_files)")
    return lines


def _peer_lines(ws: Workspace, stock: str) -> list[str]:
    """What the model should know about the stock's peers: the ones already added, or the company it is a reference peer of."""
    lines = []
    if peers := ws.peers_of(stock):
        lines.append(f"Peers of {stock} with their own folders: {', '.join(peers)}")
    if subjects := ws.peer_subjects(stock):
        lines.append(f"{stock} is a reference peer of {', '.join(subjects)}: a folder kept to compare against, not a company the user is researching on its own.")
    return lines


def _open_file_line(ws: Workspace, open_file: str | None) -> tuple[str | None, str | None, str | None]:
    """(the open file if it exists, its kind, the context line about it)."""
    if not open_file:
        return None, None, None
    try:
        ws.resolve(open_file)
    except WorkspaceError:
        return None, None, None
    kind = file_kind(open_file)
    return open_file, kind, f"Open file in the viewer: {open_file} ({kind})"


def _now(zone: ZoneInfo) -> dt.datetime:
    return dt.datetime.now(zone)


def today(settings: Settings) -> dt.date:
    """Today's date in the configured time zone (IST by default), whatever the server's own clock is set to."""
    return _now(ZoneInfo(settings.timezone)).date()


def build_context_block(ws: Workspace, settings: Settings, stock: str | None, open_file: str | None) -> str:
    """Today's date, the active stock and its files, then the thesis, the tracking and the open file."""
    stock = ws.valid_stock(stock)
    open_file, open_kind, open_line = _open_file_line(ws, open_file)
    lines = ["<context>", f"Today: {today(settings).isoformat()}", f"Active stock: {stock or 'none selected'}"]
    if open_line:
        lines.append(open_line)
    if stock:
        lines += _peer_lines(ws, stock)
        lines += _file_listing(ws, stock, settings)
    lines.append("</context>")
    blocks = ["\n".join(lines)]
    if stock:
        for name in ("thesis.md", "tracking.md"):
            rel = f"stocks/{stock}/{name}"
            text = None if rel == open_file else _read(ws, rel, settings.context_max_file_chars)
            if text:
                blocks.append(f'<file path="{rel}">\n{text}\n</file>')
    if open_file and open_kind in {"markdown", "text", "csv", "json"}:
        text = _read(ws, open_file, settings.context_max_open_file_chars)
        if text:
            blocks.append(f'<file path="{open_file}" note="currently open in the viewer">\n{text}\n</file>')
    return "\n\n".join(blocks)


def build_messages(ws: Workspace, settings: Settings, req: ChatRequest) -> list[dict]:
    # Only the newest message is expanded: an earlier /first-look or /reassess stays as typed, because its result is
    # already in the replies that followed it. Re-expanding every old command would resend pages of instructions.
    expanded = list(req.messages)
    if expanded and expanded[-1].role == "user":
        expanded[-1] = expanded[-1].model_copy(update={"text": expand_command(expanded[-1].text)})
    history = fit_budget(normalize_history(expanded), settings.chat_history_chars)
    if not history or history[-1].role != "user":
        raise ValueError("The last message must be from the user.")
    out: list[dict] = []
    for i, m in enumerate(history):
        text = f"{_render_chips(m.chips)}\n\n{m.text}".strip() if m.chips else m.text
        if i == len(history) - 1:
            text = f"{build_context_block(ws, settings, req.context.stock, req.context.open_file)}\n\n{text}"
        out.append({"role": m.role, "content": [{"text": text}]})
    return out
