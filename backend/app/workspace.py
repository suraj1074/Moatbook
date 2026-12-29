"""The research workspace: a plain folder of files, one sub-folder per stock.

Every path that comes from a client or from the model goes through ``Workspace.resolve``,
which keeps it inside the workspace root (no ``..``, no absolute paths, no symlink escapes,
no hidden files).
"""
from __future__ import annotations

import datetime as dt
import os
import re
import secrets
from pathlib import Path
from typing import BinaryIO

# Starting texts for new files. They live in app/templates/ so they can be edited without touching code.
TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9&._-]{0,29}$")

# What each folder in stocks/<SYMBOL>/ is for (the AI is told the same in its prompts):
#   financials/        numbers. screener.md is raw Screener data written by code and never edited by the AI;
#                      custom-ratios.md holds ratios the AI picks for this particular company.
#   sources/           original documents (mostly PDFs), kept exactly as downloaded or uploaded. Read-only for the AI.
#   research/          the AI's rough-work folder: first look, hypotheses, deep-dive agenda and notes. Anything the AI
#                      writes that is not thesis.md, tracking.md or custom-ratios.md goes here.
#   archived_thesis/   older versions of thesis.md. Created only when a new thesis version starts, so it is not in
#                      STOCK_SUBFOLDERS.
STOCK_SUBFOLDERS = ("financials", "sources", "research")
# Folders inside sources/, one per kind of document. Anything not clearly one of these goes in other/.
#   annual-reports/    yearly annual reports
#   concalls/          earnings-call transcripts
#   presentations/     investor presentations and decks
#   announcements/     exchange filings and press releases (results, rating changes, acquisitions)
#   other/             everything else, including files the user dropped without choosing a folder
SOURCE_FOLDERS = ("annual-reports", "concalls", "presentations", "announcements", "other")
DEFAULT_SOURCE_FOLDER = "other"
FOLDER_ORDER = {"financials": 0, "sources": 1, "research": 2, "archived_thesis": 3}
PINNED_FILES = {"thesis.md": 0, "tracking.md": 1}

TEXT_EXTS = {".md", ".txt", ".csv", ".json"}
UPLOAD_EXTS = {
    ".pdf", ".md", ".txt", ".csv", ".json",
    ".xlsx", ".xls", ".docx", ".pptx", ".html", ".htm",
}

def load_template(name: str) -> str:
    return (TEMPLATE_DIR / name).read_text(encoding="utf-8")


def write_atomic(path: Path, text: str) -> None:
    """Write a file so a crash or a second writer can never leave it half-written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.part")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class WorkspaceError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


def file_kind(path: Path | str) -> str:
    ext = Path(path).suffix.lower()
    return {
        ".md": "markdown", ".pdf": "pdf", ".txt": "text", ".csv": "csv", ".json": "json",
    }.get(ext, "other")


def safe_filename(name: str) -> str:
    name = Path(name.replace("\\", "/")).name.strip()
    name = re.sub(r"[\x00-\x1f]", "", name)
    if not name or name.startswith("."):
        raise WorkspaceError("Invalid file name")
    ext = Path(name).suffix.lower()
    if ext not in UPLOAD_EXTS:
        raise WorkspaceError(f"File type '{ext or 'none'}' is not supported")
    return name


class Workspace:
    def __init__(self, root: Path) -> None:
        self.root = Path(root).expanduser().resolve()

    # ----- setup -----
    def ensure(self) -> Path:
        (self.root / "stocks").mkdir(parents=True, exist_ok=True)
        readme = self.root / "README.md"
        if not readme.exists():
            readme.write_text(load_template("workspace-readme.md"), encoding="utf-8")
        return self.root

    # ----- paths -----
    def resolve(self, rel: str, must_exist: bool = True) -> Path:
        if not isinstance(rel, str) or "\x00" in rel:
            raise WorkspaceError("Invalid path")
        rel = rel.strip()
        if rel.startswith(("/", "~")):
            raise WorkspaceError("Path must be relative to the workspace")
        parts = [p for p in rel.split("/") if p not in ("", ".")]
        if any(p == ".." or p.startswith(".") for p in parts):
            raise WorkspaceError("Invalid path")
        candidate = (self.root.joinpath(*parts)).resolve()
        if candidate != self.root and not candidate.is_relative_to(self.root):
            raise WorkspaceError("Invalid path")
        if must_exist and not candidate.exists():
            raise WorkspaceError(f"Not found: {rel}", 404)
        return candidate

    def rel(self, path: Path) -> str:
        return path.resolve().relative_to(self.root).as_posix()

    def valid_stock(self, symbol: str | None) -> str | None:
        """Return the symbol if it names an existing stock folder, else None."""
        if not symbol or not SYMBOL_RE.fullmatch(symbol):
            return None
        return symbol if (self.root / "stocks" / symbol).is_dir() else None

    # ----- listing -----
    def _sort_key(self, node: dict, stock_root: bool):
        if stock_root and node["type"] == "file" and node["name"] in PINNED_FILES:
            return (0, PINNED_FILES[node["name"]], node["name"].lower())
        if node["type"] == "dir":
            rank = FOLDER_ORDER.get(node["name"], 9) if stock_root else 0
            return (1, rank, node["name"].lower())
        return (2, 0, node["name"].lower())

    def _node(self, path: Path, stock_root: bool = False) -> dict | None:
        if path.name.startswith("."):
            return None
        try:
            real = path.resolve()
        except OSError:
            return None
        if not real.is_relative_to(self.root):
            return None  # symlink pointing outside the workspace
        rel = path.relative_to(self.root).as_posix()
        if path.is_dir():
            children = []
            for child in path.iterdir():
                node = self._node(child)
                if node:
                    children.append(node)
            node = {"name": path.name, "path": rel, "type": "dir", "children": children}
            node["children"].sort(key=lambda n: self._sort_key(n, stock_root))
            return node
        if path.is_file():
            return {"name": path.name, "path": rel, "type": "file", "size": path.stat().st_size}
        return None

    def tree(self) -> dict:
        stocks_dir = self.root / "stocks"
        stocks = []
        if stocks_dir.is_dir():
            for d in sorted(stocks_dir.iterdir(), key=lambda p: p.name.lower()):
                if d.is_dir() and not d.name.startswith("."):
                    node = self._node(d, stock_root=True)
                    if node:
                        node["is_stock"] = True
                        stocks.append(node)
        return {"stocks": stocks}

    def list_dir(self, rel: str = "") -> list[dict]:
        d = self.resolve(rel)
        if not d.is_dir():
            raise WorkspaceError(f"Not a folder: {rel}")
        out = []
        for child in sorted(d.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
            node = self._node(child)
            if node:
                out.append({
                    "path": node["path"],
                    "type": node["type"],
                    **({"size": node["size"]} if node["type"] == "file" else {}),
                })
        return out

    # ----- stocks -----
    def create_stock(self, symbol: str, name: str | None = None) -> str:
        symbol = (symbol or "").strip().upper()
        if not SYMBOL_RE.match(symbol):
            raise WorkspaceError("Use the NSE symbol: letters, digits, & . _ - (max 30 characters)")
        stock_dir = self.root / "stocks" / symbol
        if stock_dir.exists():
            raise WorkspaceError(f"{symbol} already exists", 409)
        stock_dir.mkdir(parents=True)
        for sub in STOCK_SUBFOLDERS:
            (stock_dir / sub).mkdir()
        for sub in SOURCE_FOLDERS:
            (stock_dir / "sources" / sub).mkdir()
        today = dt.date.today().isoformat()
        clean_name = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f]", " ", name or "")).strip()
        company = f"Company: {clean_name}\n\n" if clean_name else ""
        (stock_dir / "thesis.md").write_text(
            load_template("thesis.md").format(symbol=symbol, today=today, company=company), encoding="utf-8"
        )
        (stock_dir / "tracking.md").write_text(load_template("tracking.md").format(symbol=symbol, today=today), encoding="utf-8")
        return symbol

    # ----- reading -----
    def read_text(self, rel: str, max_bytes: int = 2_000_000) -> tuple[str, bool]:
        path = self.resolve(rel)
        if not path.is_file():
            raise WorkspaceError(f"Not a file: {rel}")
        if path.suffix.lower() not in TEXT_EXTS:
            raise WorkspaceError("Not a text file", 415)
        data = path.read_bytes()
        truncated = len(data) > max_bytes
        return data[:max_bytes].decode("utf-8", errors="replace"), truncated

    # ----- uploads -----
    def save_upload(self, rel_dir: str, filename: str, stream: BinaryIO, max_bytes: int) -> str:
        dir_path = self.resolve(rel_dir, must_exist=False)
        parts = dir_path.relative_to(self.root).parts if dir_path != self.root else ()
        if len(parts) < 2 or parts[0] != "stocks":
            raise WorkspaceError("Upload into a stock folder (stocks/<SYMBOL>/...)")
        if not (self.root / "stocks" / parts[1]).is_dir():
            raise WorkspaceError(f"Unknown stock: {parts[1]}", 404)
        if len(parts) == 2:  # dropped on the company itself: documents belong in sources/
            dir_path = dir_path / "sources"
            parts = (*parts, "sources")
        if parts[2:] == ("sources",):  # not filed by the user: keep them together and out of the way
            dir_path = dir_path / DEFAULT_SOURCE_FOLDER
        name = safe_filename(filename)

        dir_path.mkdir(parents=True, exist_ok=True)
        if not dir_path.resolve().is_relative_to(self.root):
            raise WorkspaceError("Invalid path")

        target = dir_path / name
        stem, suffix, n = target.stem, target.suffix, 1
        while target.exists():
            target = dir_path / f"{stem} ({n}){suffix}"
            n += 1

        tmp = dir_path / f".upload-{secrets.token_hex(6)}.part"
        written = 0
        try:
            with open(tmp, "wb") as out:
                while chunk := stream.read(1024 * 1024):
                    written += len(chunk)
                    if written > max_bytes:
                        raise WorkspaceError(f"File is larger than {max_bytes // (1024 * 1024)} MB", 413)
                    out.write(chunk)
            os.replace(tmp, target)
        finally:
            if tmp.exists():
                tmp.unlink()
        return self.rel(target)
