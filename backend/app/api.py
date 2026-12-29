from __future__ import annotations

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse

from app.config import Settings
from app.schemas import CreateStock
from app.workspace import TEXT_EXTS, Workspace, WorkspaceError

router = APIRouter(prefix="/api")


def _ws(request: Request) -> Workspace:
    return request.app.state.workspace


def _settings(request: Request) -> Settings:
    return request.app.state.settings


@router.get("/health")
def health(request: Request) -> dict:
    return {"ok": True}


@router.get("/models")
def models(request: Request) -> dict:
    s = _settings(request)
    return {
        "default": s.default_model,
        "models": [{"key": k, "label": v.label} for k, v in s.models.items()],
    }


@router.get("/tree")
def tree(request: Request) -> dict:
    return _ws(request).tree()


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
