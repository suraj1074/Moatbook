from __future__ import annotations

import json
import logging
from collections import OrderedDict
from collections.abc import Iterator

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from app import chats as chats_mod
from app.agent.commands import list_commands
from app.agent.loop import run_agent
from app.config import Settings
from app.llm.bedrock import LLMError
from app.schemas import ChatRequest, ChatUpdate, CreateStock, NewChat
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
        "workspace": str(_ws(request).root),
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


@router.get("/chats/{key}")
def list_chats(key: str, request: Request) -> dict:
    return {"chats": _chat_call(chats_mod.list_chats, _ws(request), key)}


@router.post("/chats/{key}", status_code=201)
def create_chat(key: str, body: NewChat, request: Request) -> dict:
    return _chat_call(chats_mod.create, _ws(request), key, body.title, body.messages)


@router.get("/chats/{key}/{chat_id}")
def get_chat(key: str, chat_id: str, request: Request) -> dict:
    return _chat_call(chats_mod.get, _ws(request), key, chat_id)


@router.put("/chats/{key}/{chat_id}")
def update_chat(key: str, chat_id: str, body: ChatUpdate, request: Request) -> dict:
    chat = _chat_call(chats_mod.update, _ws(request), key, chat_id, body.title, body.messages)
    return {k: chat[k] for k in ("id", "title", "created", "updated")} | {"count": len(chat["messages"])}


@router.delete("/chats/{key}/{chat_id}")
def delete_chat(key: str, chat_id: str, request: Request) -> dict:
    _chat_call(chats_mod.delete, _ws(request), key, chat_id)
    return {"deleted": chat_id}


@router.get("/commands")
def commands() -> dict:
    return {"commands": list_commands()}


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
            text, is_error = mcp.call("search_company", {"query": q}, timeout=20)
            payload = json.loads(text)
        except (McpUnavailable, ValueError):
            return {"results": [], "available": False}
        raw = [] if is_error or payload.get("status") == "error" else (payload.get("data") or {}).get("results", [])
        _SEARCH_CACHE[key] = raw
        while len(_SEARCH_CACHE) > 200:
            _SEARCH_CACHE.popitem(last=False)
    ws = _ws(request)
    results = []
    for r in raw:
        symbol = str(r.get("symbol", "")).strip().upper()
        if SYMBOL_RE.match(symbol):
            results.append({"symbol": symbol, "name": str(r.get("name", symbol))[:120], "added": ws.valid_stock(symbol) is not None})
    return {"results": results[:8], "available": True}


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
    saved, errors = [], []
    for f in files:
        try:
            saved.append(ws.save_upload(dir, f.filename or "", f.file, settings.max_upload_mb * 1024 * 1024))
        except WorkspaceError as exc:
            errors.append({"name": f.filename, "error": exc.message})
    return {"saved": saved, "errors": errors}


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post("/chat")
def chat(req: ChatRequest, request: Request) -> StreamingResponse:
    ws, settings = _ws(request), _settings(request)

    def stream() -> Iterator[str]:
        try:
            llm = request.app.state.llm_factory()
            mcp = request.app.state.mcp
            if mcp is not None:
                mcp.maybe_restart()
                mcp.wait_ready(timeout=20)
            for event in run_agent(ws, llm, settings, req, mcp, request.app.state.fetch):
                yield _sse(event)
        except LLMError as exc:
            yield _sse({"type": "error", "message": str(exc)})
        except Exception:  # noqa: BLE001
            log.exception("chat failed")
            yield _sse({"type": "error", "message": "Something went wrong on the server. See the backend log."})
        yield _sse({"type": "done"})

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
