from __future__ import annotations

import json
import logging
from collections.abc import Iterator

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from app import chats as chats_mod
from app.agent.commands import list_commands
from app.agent.loop import run_agent
from app.config import Settings
from app.llm.base import LLMError
from app.schemas import ChatRequest, ChatUpdate, CreateStock, NewChat, check_chat_request
from app.workspace import TEXT_EXTS, Workspace, WorkspaceError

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


@router.get("/commands")
def commands() -> dict:
    return {"commands": list_commands()}


@router.get("/tree")
def tree(request: Request) -> dict:
    return _ws(request).tree()


@router.get("/companies/search")
def search_companies(q: str, request: Request) -> dict:
    """Look a company up by name or symbol (Screener), for the add-company dialog."""
    return request.app.state.company_search.search(q, request.app.state.mcp, _ws(request))


@router.post("/stocks", status_code=201)
def create_stock(body: CreateStock, request: Request) -> dict:
    symbol = _ws(request).create_stock(body.symbol, body.name)
    return {"symbol": symbol, "path": f"stocks/{symbol}", "thesis": f"stocks/{symbol}/thesis.md"}


@router.post("/stocks/{symbol}/promote")
def promote_peer(symbol: str, request: Request) -> dict:
    """Make a reference peer a stock of its own (it leaves its group in the explorer and gets a thesis and tracking file)."""
    _ws(request).promote_peer(symbol)
    return {"symbol": symbol.upper(), "path": f"stocks/{symbol.upper()}"}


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


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post("/chat")
def chat(req: ChatRequest, request: Request) -> StreamingResponse:
    ws, settings = _ws(request), _settings(request)
    try:
        check_chat_request(req, settings)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    def stream() -> Iterator[str]:
        try:
            llm = request.app.state.llm_factory(req.model)
            mcp = request.app.state.mcp
            if mcp is not None:
                mcp.maybe_restart()
                mcp.wait_ready()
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
