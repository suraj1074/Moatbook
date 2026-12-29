from __future__ import annotations

import json
import logging
from collections import OrderedDict

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse

from app import chats as chats_mod
from app.config import Settings
from app.schemas import ChatUpdate, CreateStock, NewChat
from app.mcp_bridge import McpUnavailable
from app.workspace import SYMBOL_RE, TEXT_EXTS, Workspace, WorkspaceError

log = logging.getLogger("moatbook.api")
router = APIRouter(prefix="/api")


def _ws(request: Request) -> Workspace:
    return request.app.state.workspace


def _settings(request: Request) -> Settings:
    return request.app.state.settings


@router.get("/health")
def health(request: Request) -> dict:
    mcp = request.app.state.mcp
    return {
        "ok": True,
                "data_tools": mcp.status if mcp else "disabled",
    }


@router.get("/models")
def models(request: Request) -> dict:
    s = _settings(request)
    return {
        "default": s.default_model,
        "models": [{"key": k, "label": v.label} for k, v in s.models.items()],
    }


def _chat_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except chats_mod.ChatError as exc:
        raise WorkspaceError(exc.message, exc.status) from exc


@router.get("/chats/{company}")
def list_chats(company: str, request: Request) -> dict:
    return {"chats": _chat_call(chats_mod.list_chats, _ws(request), company)}


@router.post("/chats/{company}", status_code=201)
def create_chat(company: str, body: NewChat, request: Request) -> dict:
    return _chat_call(chats_mod.create, _ws(request), _settings(request), company, body.title)


@router.get("/chats/{company}/{chat_id}")
def get_chat(company: str, chat_id: str, request: Request) -> dict:
    return _chat_call(chats_mod.get, _ws(request), company, chat_id)


@router.put("/chats/{company}/{chat_id}")
def update_chat(company: str, chat_id: str, body: ChatUpdate, request: Request) -> dict:
    chat = _chat_call(chats_mod.update, _ws(request), _settings(request), company, chat_id, body.title, body.messages)
    return {k: chat[k] for k in ("id", "title", "created", "updated")} | {"count": len(chat["messages"])}


@router.delete("/chats/{company}/{chat_id}")
def delete_chat(company: str, chat_id: str, request: Request) -> dict:
    _chat_call(chats_mod.delete, _ws(request), company, chat_id)
    return {"deleted": chat_id}


@router.get("/tree")
def tree(request: Request) -> dict:
    return _ws(request).tree()


_SEARCH_CACHE: OrderedDict[str, list[dict]] = OrderedDict()


@router.get("/companies/search")
def search_companies(q: str, request: Request) -> dict:
    """Look a company up by name or symbol (Screener), for the add-company dialog."""
    q = q.strip()
    if len(q) < 2 or len(q) > 60:
        return {"results": [], "available": True}
    mcp = request.app.state.mcp
    if mcp is None or mcp.status != "ready":
        return {"results": [], "available": False}
    key = q.lower()
    raw = _SEARCH_CACHE.get(key)
    if raw is None:
        try:
            text, is_error = mcp.call("search_company", {"query": q}, timeout=_settings(request).company_search_timeout_s)
            payload = json.loads(text)
        except (McpUnavailable, ValueError):
            return {"results": [], "available": False}
        raw = [] if is_error or payload.get("status") == "error" else (payload.get("data") or {}).get("results", [])
        _SEARCH_CACHE[key] = raw
        while len(_SEARCH_CACHE) > _settings(request).company_search_cache_size:
            _SEARCH_CACHE.popitem(last=False)
    ws = _ws(request)
    results = []
    for r in raw:
        symbol = str(r.get("symbol", "")).strip().upper()
        if SYMBOL_RE.match(symbol):
            results.append({"symbol": symbol, "name": str(r.get("name", symbol))[:120], "added": ws.valid_stock(symbol) is not None})
    return {"results": results[: _settings(request).company_search_max_results], "available": True}


@router.post("/stocks", status_code=201)
def create_stock(body: CreateStock, request: Request) -> dict:
    symbol = _ws(request).create_stock(body.symbol, body.name)
    return {"symbol": symbol, "path": f"stocks/{symbol}", "thesis": f"stocks/{symbol}/thesis.md"}


@router.get("/files/text")
def read_text(path: str, request: Request) -> dict:
    content, truncated = _ws(request).read_text(path)
    return {"path": path, "content": content, "truncated": truncated}


@router.get("/files/raw")
def raw(path: str, request: Request) -> FileResponse:
    p = _ws(request).resolve(path)
    if not p.is_file():
        raise WorkspaceError(f"Not a file: {path}")
    ext = p.suffix.lower()
    if ext == ".pdf":
        return FileResponse(p, media_type="application/pdf", filename=p.name, content_disposition_type="inline")
    if ext in TEXT_EXTS:
        # Served as plain text so a browser never interprets it as HTML.
        return FileResponse(p, media_type="text/plain; charset=utf-8", filename=p.name, content_disposition_type="inline")
    return FileResponse(p, media_type="application/octet-stream", filename=p.name, content_disposition_type="attachment")


@router.post("/files/upload")
def upload(request: Request, dir: str = Form(...), files: list[UploadFile] = File(...)) -> dict:
    ws, settings = _ws(request), _settings(request)
    if len(files) > settings.max_upload_files:
        raise WorkspaceError(f"Too many files in one upload (limit {settings.max_upload_files}).", 413)
    saved, errors = [], []
    for f in files:
        try:
            saved.append(ws.save_upload(dir, f.filename or "", f.file, settings.max_upload_mb * 1024 * 1024))
        except WorkspaceError as exc:
            errors.append({"name": f.filename, "error": exc.message})
    return {"saved": saved, "errors": errors}
