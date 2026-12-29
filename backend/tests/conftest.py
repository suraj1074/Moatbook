from __future__ import annotations

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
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
