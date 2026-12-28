"""One-off migration of a company folder from the old layout to the current one.

Old: calls/ filings/ presentations/ data/ journal/ thesis-versions/, risks.md, hypotheses.md, deep-dives.md at the top.
New: thesis.md tracking.md financials/ sources/ research/ archived_thesis/.

Step 1 (`restructure`) only moves files and fixes the paths cited inside the markdown files; no content is rewritten.
Step 2 (`convert_documents`) has the model write the new thesis.md and tracking.md from the old notes. Running the
migration is the user's approval, so the model writes directly; the user reviews the files afterwards.
"""
from __future__ import annotations

import datetime as dt
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from app.agent.commands import playbook_text
from app.agent.loop import run_agent
from app.config import Settings
from app.edits import write_atomic
from app.financials import refresh
from app.llm.bedrock import LLM
from app.mcp_bridge import McpBridge
from app.schemas import ChatMessage, ChatRequest
from app.workspace import DEFAULT_SOURCE_FOLDER, SOURCE_FOLDERS, STOCK_SUBFOLDERS, Workspace

# old folder -> where its files go now. filings/ held a mix, so its files are sorted by name afterwards.
DOC_FOLDERS = {"calls": "sources/concalls", "presentations": "sources/presentations", "filings": "sources"}
# One-off sorting of existing files by the tag in their name (the app's own downloads carry one). Used only by migration.
SOURCE_PATTERNS = (
    ("concalls", re.compile(r"concall|con-call|transcript|earnings[-_ ]call")),
    ("presentations", re.compile(r"presentation|investor[-_ ]pres|(^|[-_ ])ppt")),
    ("announcements", re.compile(r"announcement")),
    ("annual-reports", re.compile(r"annual|(^|[-_ ])ar([-_ .]|$)")),
)
def source_folder_for(name: str) -> str:
    low = name.lower()
    for folder, pattern in SOURCE_PATTERNS:
        if pattern.search(low):
            return folder
    return DEFAULT_SOURCE_FOLDER
LOOSE_FOLDERS = ("data", "journal")


@dataclass
class Report:
    symbol: str
    backup: str | None = None
    moved: list[str] = field(default_factory=list)
    rewritten: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def text(self) -> str:
        lines = [f"{self.symbol}: migration report"]
        if self.backup:
            lines.append(f"  backup: {self.backup}")
        lines += [f"  moved {len(self.moved)} file(s); rewrote citations in {len(self.rewritten)} file(s); removed {len(self.removed)} item(s)"]
        lines += [f"  note: {n}" for n in self.notes]
        return "\n".join(lines)


def backup_workspace(ws: Workspace) -> Path:
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    target = ws.root.parent / f"{ws.root.name}.backup-{stamp}"
    shutil.copytree(ws.root, target)
    return target


def _unique(dest: Path) -> Path:
    if not dest.exists():
        return dest
    n = 1
    while True:
        candidate = dest.with_name(f"{dest.stem} ({n}){dest.suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def _move_all(src_dir: Path, dest_dir: Path, report: Report, base: Path) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    for f in sorted(p for p in src_dir.rglob("*") if p.is_file() and not p.name.startswith(".")):
        target = _unique(dest_dir / f.name)
        shutil.move(str(f), target)
        report.moved.append(f"{f.relative_to(base)} -> {target.relative_to(base)}")
    # drop the emptied folder tree (including hidden junk such as .DS_Store)
    shutil.rmtree(src_dir, ignore_errors=True)
    report.removed.append(f"{src_dir.relative_to(base)}/")


def citation_rewrites(symbol: str) -> list[tuple[re.Pattern, str]]:
    s = re.escape(f"stocks/{symbol}")
    return [
        (re.compile(rf"{s}/calls/"), f"stocks/{symbol}/sources/concalls/"),
        (re.compile(rf"{s}/presentations/"), f"stocks/{symbol}/sources/presentations/"),
        (re.compile(rf"{s}/filings/"), f"stocks/{symbol}/sources/"),
        (re.compile(rf"{s}/(hypotheses\.md|deep-dives\.md)"), rf"stocks/{symbol}/research/\1"),
        (re.compile(rf"{s}/thesis-versions/"), f"stocks/{symbol}/archived_thesis/"),
    ]


def sort_sources(base: Path, symbol: str, report: Report, root: Path) -> list[tuple[re.Pattern, str]]:
    """File loose documents in sources/ into its type folders. Returns the citation fixes for the files it moved."""
    sources = base / "sources"
    for sub in SOURCE_FOLDERS:
        (sources / sub).mkdir(parents=True, exist_ok=True)
    fixes: list[tuple[re.Pattern, str]] = []
    for f in sorted(p for p in sources.iterdir() if p.is_file() and not p.name.startswith(".")):
        sub = source_folder_for(f.name)
        target = _unique(sources / sub / f.name)
        shutil.move(str(f), target)
        report.moved.append(f"{f.relative_to(root)} -> {target.relative_to(root)}")
        if sub == DEFAULT_SOURCE_FOLDER:
            report.notes.append(f"{f.name} was not recognised as a call, report, deck or announcement; it is in sources/{sub}/")
        fixes.append((re.compile(rf"stocks/{re.escape(symbol)}/sources/{re.escape(f.name)}(?![\w-])"), f"stocks/{symbol}/sources/{sub}/{target.name}"))
    return fixes
def rewrite_citations(ws: Workspace, base: Path, symbol: str, rules: list[tuple[re.Pattern, str]], report: Report) -> None:
    """Apply path fixes to every markdown file of the company and to its saved chats."""
    files = [md for md in sorted(base.rglob("*.md")) if not any(part.startswith(".") for part in md.relative_to(base).parts)]
    chats = ws.root / ".chats" / symbol
    if chats.is_dir():
        files += sorted(chats.glob("*.json"))
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        new = text
        for pattern, repl in rules:
            new = pattern.sub(repl, new)
        if new != text:
            write_atomic(f, new)
            report.rewritten.append(str(f.relative_to(ws.root)))
def organise_sources(ws: Workspace, symbol: str) -> Report:
    """For a company already in the current layout: file its loose documents into the type folders and fix citations."""
    symbol = ws.valid_stock(symbol) or ""
    if not symbol:
        raise ValueError("Unknown stock")
    base = ws.root / "stocks" / symbol
    report = Report(symbol)
    rules = sort_sources(base, symbol, report, ws.root)
    rewrite_citations(ws, base, symbol, rules, report)
    return report
def restructure(ws: Workspace, symbol: str) -> Report:
    """Move files into the new folders and fix cited paths. Idempotent: running it again changes nothing."""
    symbol = ws.valid_stock(symbol) or ""
    if not symbol:
        raise ValueError("Unknown stock")
    base = ws.root / "stocks" / symbol
    report = Report(symbol)
    for sub in STOCK_SUBFOLDERS:
        (base / sub).mkdir(exist_ok=True)

    for name, dest in DOC_FOLDERS.items():
        if (base / name).is_dir():
            _move_all(base / name, base / dest, report, ws.root)
    rules_for_files = sort_sources(base, symbol, report, ws.root)
    for name in LOOSE_FOLDERS:
        d = base / name
        if d.is_dir():
            if any(p.is_file() and not p.name.startswith(".") for p in d.rglob("*")):
                report.notes.append(f"{name}/ had files; they were moved into research/")
                _move_all(d, base / "research", report, ws.root)
            else:
                shutil.rmtree(d, ignore_errors=True)
                report.removed.append(f"{d.relative_to(ws.root)}/ (empty)")
    for loose in ("hypotheses.md", "deep-dives.md"):
        f = base / loose
        if f.is_file():
            target = _unique(base / "research" / loose)
            shutil.move(str(f), target)
            report.moved.append(f"{f.relative_to(ws.root)} -> {target.relative_to(ws.root)}")
    old_versions = base / "thesis-versions"
    if old_versions.is_dir():
        target = base / "archived_thesis"
        if target.exists():
            _move_all(old_versions, target, report, ws.root)
        else:
            old_versions.rename(target)
            report.moved.append("thesis-versions/ -> archived_thesis/")

    rewrite_citations(ws, base, symbol, citation_rewrites(symbol) + rules_for_files, report)
    return report


# ---------------------------------------------------------------- AI conversion
def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def convert_documents(
    ws: Workspace, symbol: str, llm: LLM, settings: Settings, mcp: McpBridge | None, log: Callable[[str], None] = print,
) -> list[str]:
    """Have the model write the new thesis.md and tracking.md. Returns the paths it wrote."""
    base = ws.root / "stocks" / symbol
    old_thesis, old_risks = _read(base / "thesis.md"), _read(base / "risks.md")
    message = (
        f"{playbook_text('_convert-layout')}\n\n"
        f"<old_thesis>\n{old_thesis}\n</old_thesis>\n\n<old_risks>\n{old_risks}\n</old_risks>"
    )
    req = ChatRequest(messages=[ChatMessage(role="user", text=message)], context={"stock": symbol, "open_file": None}, model=settings.default_model)
    wrote: list[str] = []
    for event in run_agent(ws, llm, settings, req, mcp):
        if event["type"] == "file_edited":
            wrote.append(event["path"])
            log(f"  wrote {event['path']} (+{event['additions']}/-{event['deletions']})")
        elif event["type"] == "tool_end" and not event["ok"]:
            log(f"  tool said: {event['summary'][:140]}")
        elif event["type"] == "error":
            log(f"  error: {event['message']}")
    needed = {f"stocks/{symbol}/thesis.md", f"stocks/{symbol}/tracking.md"}
    if not needed <= set(wrote):
        raise RuntimeError("The model did not write both thesis.md and tracking.md; check the files before using them.")
    (base / "risks.md").unlink(missing_ok=True)
    return wrote


def migrate(
    ws: Workspace, symbol: str, llm: LLM | None, settings: Settings, mcp: McpBridge | None,
    backup: bool = True, log: Callable[[str], None] = print,
) -> Report:
    symbol = (symbol or "").strip().upper()
    if ws.valid_stock(symbol) is None:
        raise ValueError(f"No such stock: {symbol}")
    report_backup = None
    if backup:
        report_backup = str(backup_workspace(ws))
        log(f"backup written to {report_backup}")
    report = restructure(ws, symbol)
    report.backup = report_backup
    log(f"restructured: {len(report.moved)} moved, {len(report.rewritten)} files with citations fixed")

    if mcp is not None and mcp.wait_ready(30):
        def call(name: str, args: dict) -> dict:
            import json

            text, is_error = mcp.call(name, args, timeout=60)
            payload = json.loads(text)
            if is_error or payload.get("status") == "error":
                raise ValueError(str(payload.get("reason") or "data tool error")[:100])
            return payload.get("data") or {}

        result = refresh(ws, call, symbol)
        log(result.summary())
        if result.failed:
            report.notes.append("some Screener sections were not refreshed: " + ", ".join(result.failed))
    else:
        report.notes.append("data service unavailable: financials/screener.md was not generated")

    if llm is not None:
        convert_documents(ws, symbol, llm, settings, mcp, log)
        log("converted thesis.md and tracking.md")
    return report
