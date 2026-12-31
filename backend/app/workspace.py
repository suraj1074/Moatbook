"""The research workspace: a plain folder of files, one sub-folder per stock.

Every path that comes from a client or from the model goes through ``Workspace.resolve``,
which keeps it inside the workspace root (no ``..``, no absolute paths, no symlink escapes,
no hidden files).
"""
from __future__ import annotations

import datetime as dt
import json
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
STOCK_SUBFOLDERS = ("financials", "sources", "research")
# Folders inside sources/, one per kind of document. Anything not clearly one of these goes in other/.
#   annual-reports/    yearly annual reports
#   concalls/          earnings-call transcripts
#   presentations/     investor presentations and decks
#   announcements/     exchange filings and press releases (results, acquisitions)
#   credit-ratings/    rating agency reports and rationales, as PDFs or saved web pages
#   other/             everything else, including files the user dropped without choosing a folder
SOURCE_FOLDERS = ("annual-reports", "concalls", "presentations", "announcements", "credit-ratings", "other")
DEFAULT_SOURCE_FOLDER = "other"
# A peer is a stock folder like any other, so every tool works on it unchanged. A hidden marker file in the peer's folder
# says which companies it was added for. "reference" is true for a folder made only to support another company's research:
# the explorer groups it under that company. It turns false when the user promotes the peer to a stock of its own.
PEER_MARKER = ".peer-of.json"
FOLDER_ORDER = {"financials": 0, "sources": 1, "research": 2}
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
        """The stocks with their files. A reference peer is listed under each company it supports (as `peers`) instead of at the top."""
        stocks_dir = self.root / "stocks"
        nodes: dict[str, dict] = {}
        if stocks_dir.is_dir():
            for d in sorted(stocks_dir.iterdir(), key=lambda p: p.name.lower()):
                if d.is_dir() and not d.name.startswith("."):
                    node = self._node(d, stock_root=True)
                    if node:
                        node["is_stock"] = True
                        nodes[d.name] = node
        grouped: dict[str, list[dict]] = {}
        linked: dict[str, list[str]] = {}
        top: list[dict] = []
        for symbol, node in nodes.items():
            info = self._peer_info(symbol)
            homes = [s for s in (info or {}).get("subjects", []) if s in nodes and s != symbol]
            for subject in homes:
                linked.setdefault(subject, []).append(symbol)
            if info and info.get("reference") and homes:
                node["is_peer"] = True
                for subject in homes:
                    grouped.setdefault(subject, []).append(node)
            else:
                top.append(node)
        for node in top:
            if node["name"] in grouped:
                node["peers"] = grouped[node["name"]]
            if node["name"] in linked:
                node["peer_symbols"] = linked[node["name"]]   # every peer, also those that are companies of their own
        return {"stocks": top}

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
    def _make_folders(self, symbol: str) -> Path:
        stock_dir = self.root / "stocks" / symbol
        stock_dir.mkdir(parents=True)
        for sub in STOCK_SUBFOLDERS:
            (stock_dir / sub).mkdir()
        for sub in SOURCE_FOLDERS:
            (stock_dir / "sources" / sub).mkdir()
        return stock_dir

    def _write_core_documents(self, symbol: str, name: str | None) -> None:
        """thesis.md and tracking.md from their templates, for whichever of the two does not exist yet."""
        stock_dir = self.root / "stocks" / symbol
        today = dt.date.today().isoformat()
        clean_name = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f]", " ", name or "")).strip()
        company = f"Company: {clean_name}\n\n" if clean_name else ""
        if not (stock_dir / "thesis.md").exists():
            (stock_dir / "thesis.md").write_text(
                load_template("thesis.md").format(symbol=symbol, today=today, company=company), encoding="utf-8"
            )
        if not (stock_dir / "tracking.md").exists():
            (stock_dir / "tracking.md").write_text(load_template("tracking.md").format(symbol=symbol, today=today), encoding="utf-8")

    def create_stock(self, symbol: str, name: str | None = None) -> str:
        symbol = (symbol or "").strip().upper()
        if not SYMBOL_RE.match(symbol):
            raise WorkspaceError("Use the NSE symbol: letters, digits, & . _ - (max 30 characters)")
        if (self.root / "stocks" / symbol).exists():
            info = self._peer_info(symbol)
            if info and info.get("reference"):   # adding a company that is only a reference peer makes it a stock of its own
                self.promote_peer(symbol)
                return symbol
            raise WorkspaceError(f"{symbol} already exists", 409)
        self._make_folders(symbol)
        self._write_core_documents(symbol, name)
        return symbol

    # ----- peers -----
    def _peer_info(self, symbol: str) -> dict | None:
        """The contents of a stock's peer marker, or None when it has none (or an unreadable one)."""
        try:
            data = json.loads((self.root / "stocks" / symbol / PEER_MARKER).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or not isinstance(data.get("subjects"), list):
            return None
        return data

    def peers_of(self, subject: str) -> list[str]:
        """The peers added for a company, by symbol."""
        stocks_dir = self.root / "stocks"
        if not stocks_dir.is_dir():
            return []
        found = []
        for d in sorted(stocks_dir.iterdir(), key=lambda p: p.name):
            if d.is_dir() and not d.name.startswith("."):
                info = self._peer_info(d.name)
                if info and subject in info["subjects"] and d.name != subject:
                    found.append(d.name)
        return found

    def peer_subjects(self, symbol: str) -> list[str]:
        """The companies a reference peer supports (empty for an ordinary stock)."""
        info = self._peer_info(symbol)
        return list(info["subjects"]) if info and info.get("reference") else []

    def add_peer(self, subject: str, peer: str, name: str | None = None, max_peers: int = 5) -> tuple[str, bool]:
        """Link `peer` to `subject`, making a reference folder for it if it has none. Returns (peer symbol, folder was created).

        A company that already has a folder is only linked, and stays where it is in the explorer.
        """
        subject = (subject or "").strip().upper()
        peer = (peer or "").strip().upper()
        if self.valid_stock(subject) is None:
            raise WorkspaceError(f"There is no stock folder '{subject}'.", 404)
        if not SYMBOL_RE.fullmatch(peer):
            raise WorkspaceError("Use the NSE symbol: letters, digits, & . _ - (max 30 characters)")
        if peer == subject:
            raise WorkspaceError(f"{subject} cannot be its own peer.")
        if self.peer_subjects(subject):
            raise WorkspaceError(f"{subject} is a reference peer. Peers are added to the company being researched; add {subject} as a company first.", 409)
        current = self.peers_of(subject)
        if peer in current:
            return peer, False
        if len(current) >= max_peers:
            raise WorkspaceError(f"{subject} already has {len(current)} peers ({', '.join(current)}), the most the app allows.", 409)
        created = not (self.root / "stocks" / peer).exists()
        if created:
            self._make_folders(peer)
            info = {"subjects": [subject], "reference": True}
        else:
            info = self._peer_info(peer) or {"subjects": [], "reference": False}
            info["subjects"] = [*info["subjects"], subject]
        clean_name = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f]", " ", name or "")).strip()[:120]
        if clean_name and not info.get("name"):
            info["name"] = clean_name
        write_atomic(self.root / "stocks" / peer / PEER_MARKER, json.dumps(info))
        return peer, created

    def promote_peer(self, symbol: str) -> None:
        """Make a reference peer a stock of its own: it leaves the group in the explorer and gets a thesis and tracking file."""
        symbol = (symbol or "").strip().upper()
        info = self._peer_info(symbol)
        if self.valid_stock(symbol) is None or not info or not info.get("reference"):
            raise WorkspaceError(f"{symbol} is not a reference peer.", 409)
        info["reference"] = False
        write_atomic(self.root / "stocks" / symbol / PEER_MARKER, json.dumps(info))
        self._write_core_documents(symbol, info.get("name"))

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
