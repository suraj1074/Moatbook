from __future__ import annotations

import io

import io

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.agent.tools import ToolSession
from app.agent.tools.screener import SCREENER_TOOLS
from app.agent.tools import ToolSession
from app.agent.tools.screener import SCREENER_TOOLS
from app.config import Settings
from app.downloader import Fetched
from app.main import create_app
from app.workspace import Workspace


@pytest.fixture
def settings(tmp_path):
    return Settings(workspace=tmp_path / "ws", frontend_dist=tmp_path / "no-dist", screener_enabled=False, _env_file=None)


@pytest.fixture
def ws(settings):
    w = Workspace(settings.workspace)
    w.ensure()
    return w


@pytest.fixture
def make_client(settings):
    def _make():
        app = create_app(settings)
        return TestClient(app, base_url="http://127.0.0.1:8000")
    return _make


@pytest.fixture
def client(make_client):
    return make_client()


@pytest.fixture
def make_pdf():
    def _make(path, pages):
        doc = pymupdf.open()
        for text in pages:
            page = doc.new_page()
            page.insert_text((72, 72), text)
        doc.save(path)
        doc.close()
        return path
    return _make


# ------------------------------------------------------------------ the data tools: a fake data service and a session
DOC_URL = "https://www.bseindia.com/stockinfo/AnnPdfOpen.aspx?Pname=abc.pdf"


class FakeMcp:
    allow = SCREENER_TOOLS
    status = "ready"

    def __init__(self, replies=None):
        self.replies = replies or {}
        self.calls = []

    def specs(self):
        return [{"toolSpec": {"name": name, "description": "d", "inputSchema": {"json": {"type": "object"}}}} for name in sorted(self.allow)]

    def call(self, name, args, timeout=90):
        self.calls.append((name, args))
        reply = self.replies.get(name, '{"status":"ok","data":{}}')
        if isinstance(reply, Exception):
            raise reply
        return reply, False


def pdf_file(make_pdf, tmp_path, pages=("Guidance: revenue growth 15 to 18 percent.",)):
    path = tmp_path / "src.pdf"
    make_pdf(path, list(pages))
    return path.read_bytes()


@pytest.fixture
def session_factory(ws, settings, make_pdf, tmp_path):
    ws.create_stock("POLYCAB")
    pdf_bytes = pdf_file(make_pdf, tmp_path)
    calls = []

    def make(mcp=None, fetch=None, user_text=""):
        def default_fetch(url, max_bytes):
            calls.append(url)
            return io.BytesIO(pdf_bytes)

        return ToolSession(ws, settings, mcp, fetch or default_fetch, user_text)

    make.fetch_calls = calls
    return make


DL = {"url": DOC_URL, "stock": "POLYCAB", "kind": "earnings_call", "label": "Oct-2026"}


# ------------------------------------------------------------------ the data tools: a fake data service and a session
DOC_URL = "https://www.bseindia.com/stockinfo/AnnPdfOpen.aspx?Pname=abc.pdf"


class FakeMcp:
    allow = SCREENER_TOOLS
    status = "ready"

    def __init__(self, replies=None):
        self.replies = replies or {}
        self.calls = []

    def specs(self):
        return [{"toolSpec": {"name": name, "description": "d", "inputSchema": {"json": {"type": "object"}}}} for name in sorted(self.allow)]

    def call(self, name, args, timeout=90):
        self.calls.append((name, args))
        reply = self.replies.get(name, '{"status":"ok","data":{}}')
        if isinstance(reply, Exception):
            raise reply
        return reply, False


def pdf_file(make_pdf, tmp_path, pages=("Guidance: revenue growth 15 to 18 percent.",)):
    path = tmp_path / "src.pdf"
    make_pdf(path, list(pages))
    return path.read_bytes()


@pytest.fixture
def session_factory(ws, settings, make_pdf, tmp_path):
    ws.create_stock("POLYCAB")
    pdf_bytes = pdf_file(make_pdf, tmp_path)
    calls = []

    def make(mcp=None, fetch=None, user_message=""):
        def default_fetch(url, max_bytes, allow_html):
            calls.append(url)
            return Fetched(io.BytesIO(pdf_bytes), "pdf", url)

        return ToolSession(ws, settings, mcp, fetch or default_fetch, user_message)

    make.fetch_calls = calls
    return make


DL = {"url": DOC_URL, "stock": "POLYCAB", "kind": "earnings_call", "label": "Oct-2026"}
