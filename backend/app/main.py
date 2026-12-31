from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import router
from app.company_search import CompanySearch
from app.config import LOOPBACK_HOSTS, Settings, get_settings
from app.llm import LLM, make_llm
from app.mcp_bridge import McpBridge, default_screener_command
from app.agent.tools.screener import SCREENER_TOOLS
from app.security import LocalGuard
from app.workspace import Workspace, WorkspaceError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def create_app(
    settings: Settings | None = None,
    llm_factory: Callable[[str | None], LLM] | None = None,
    mcp: McpBridge | None = None,
    fetch: Callable | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    workspace = Workspace(settings.workspace)
    workspace.ensure()

    if mcp is None and settings.screener_enabled:
        command, args = default_screener_command()
        mcp = McpBridge(command, args, SCREENER_TOOLS, settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if mcp is not None:
            mcp.start()  # background thread; the app is usable while it starts
        yield
        if mcp is not None:
            mcp.stop()

    app = FastAPI(title="Moatbook", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.settings = settings
    app.state.workspace = workspace
    app.state.mcp = mcp
    app.state.company_search = CompanySearch(settings)
    app.state.fetch = fetch
    app.state.llm_factory = llm_factory or (lambda model_key: make_llm(settings, model_key))

    @app.exception_handler(WorkspaceError)
    async def workspace_error(_: Request, exc: WorkspaceError) -> JSONResponse:
        return JSONResponse({"detail": exc.message}, status_code=exc.status)

    app.include_router(router)

    # Serve the built frontend from the same origin when it exists (`make start`).
    if settings.frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="web")

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(LocalGuard, allowed_origins=settings.allowed_origins)
    return app


def main() -> None:
    settings = get_settings()
    # No login on this app: refuse to listen on anything but loopback.
    if settings.host not in LOOPBACK_HOSTS:
        raise SystemExit(f"Refusing to bind to {settings.host!r}: this app has no authentication and only runs on loopback.")
    uvicorn.run("app.main:create_app", factory=True, host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
