import json

def test_health_and_models(client):
    health = client.get("/api/health").json()
    assert health["ok"] is True and "workspace" not in health   # no local paths in the response
    data = client.get("/api/models").json()
    assert data["default"] == "sonnet"
    assert {m["key"] for m in data["models"]} == {"sonnet", "haiku", "opus"}


def test_security_headers_present(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "SAMEORIGIN"


def test_rejects_foreign_host(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    c = TestClient(create_app(settings), base_url="http://evil.example.com")
    assert c.get("/api/health").status_code == 400


def test_rejects_foreign_origin(client):
    r = client.post("/api/stocks", json={"symbol": "TCS"}, headers={"Origin": "https://evil.example.com"})
    assert r.status_code == 403
    assert client.get("/api/tree").json() == {"stocks": []}


def test_rejects_cross_site_fetch_metadata(client):
    assert client.get("/api/tree", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403


def test_allows_local_origins(client):
    origins = ("http://127.0.0.1:8000", "http://localhost:5173", "http://127.0.0.1:5173")
    for i, origin in enumerate(origins):
        assert client.post("/api/stocks", json={"symbol": f"S{i}"}, headers={"Origin": origin}).status_code == 201


def test_create_stock_and_tree(client):
    r = client.post("/api/stocks", json={"symbol": "infy"})
    assert r.status_code == 201 and r.json()["symbol"] == "INFY"
    assert client.post("/api/stocks", json={"symbol": "INFY"}).status_code == 409
    assert client.post("/api/stocks", json={"symbol": "../x"}).status_code == 400
    tree = client.get("/api/tree").json()
    assert tree["stocks"][0]["name"] == "INFY"


def test_read_text_and_traversal(client):
    client.post("/api/stocks", json={"symbol": "INFY"})
    r = client.get("/api/files/text", params={"path": "stocks/INFY/thesis.md"})
    assert r.status_code == 200 and "INFY" in r.json()["content"]
    assert client.get("/api/files/text", params={"path": "../../etc/passwd"}).status_code == 400
    assert client.get("/api/files/text", params={"path": "stocks/INFY/nope.md"}).status_code == 404


def test_raw_serves_pdf_inline_and_text_as_plain(client, ws, make_pdf):
    client.post("/api/stocks", json={"symbol": "INFY"})
    make_pdf(ws.root / "stocks/INFY/sources/a.pdf", ["hello"])
    r = client.get("/api/files/raw", params={"path": "stocks/INFY/sources/a.pdf"})
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline")
    (ws.root / "stocks/INFY/research/x.md").write_text("<script>alert(1)</script>")
    r = client.get("/api/files/raw", params={"path": "stocks/INFY/research/x.md"})
    assert r.headers["content-type"].startswith("text/plain")


def test_raw_forces_download_for_other_types(client, ws):
    client.post("/api/stocks", json={"symbol": "INFY"})
    (ws.root / "stocks/INFY/sources/a.html").write_text("<h1>x</h1>")
    r = client.get("/api/files/raw", params={"path": "stocks/INFY/sources/a.html"})
    assert r.headers["content-type"] == "application/octet-stream"
    assert r.headers["content-disposition"].startswith("attachment")


def test_upload_endpoint(client, ws):
    client.post("/api/stocks", json={"symbol": "INFY"})
    r = client.post(
        "/api/files/upload",
        data={"dir": "stocks/INFY/filings"},
        files=[("files", ("AR.pdf", b"%PDF-1", "application/pdf")), ("files", ("bad.exe", b"x", "application/octet-stream"))],
    )
    body = r.json()
    assert body["saved"] == ["stocks/INFY/filings/AR.pdf"]
    assert body["errors"][0]["name"] == "bad.exe"
    assert (ws.root / "stocks/INFY/filings/AR.pdf").exists()


def test_create_stock_records_company_name(client, ws):
    client.post("/api/stocks", json={"symbol": "POLYCAB", "name": "Polycab India Ltd\nignored"})
    thesis = (ws.root / "stocks/POLYCAB/thesis.md").read_text()
    assert "Company: Polycab India Ltd ignored" in thesis
    assert thesis.count("Version:") == 1


def test_upload_rejects_too_many_files(client, settings):
    settings.max_upload_files = 2
    client.post("/api/stocks", json={"symbol": "TCS"})
    files = [("files", (f"n{i}.md", b"x", "text/markdown")) for i in range(3)]
    r = client.post("/api/files/upload", data={"dir": "stocks/TCS/research"}, files=files)
    assert r.status_code == 413 and "limit 2" in r.json()["detail"]


def test_main_refuses_to_bind_outside_ipv4_loopback(monkeypatch):
    import pytest
    from app.main import main

    for host in ("::1", "0.0.0.0"):
        monkeypatch.setenv("MOATBOOK_HOST", host)
        with pytest.raises(SystemExit):
            main()


class FakeMcp:
    status = "ready"

    def __init__(self, text):
        self.text, self.calls = text, 0

    def call(self, name, args, timeout=90):
        self.calls += 1
        return self.text, False


def search_client(settings, text):
    from fastapi.testclient import TestClient

    from app.api import _SEARCH_CACHE
    from app.main import create_app

    _SEARCH_CACHE.clear()
    mcp = FakeMcp(text)
    return TestClient(create_app(settings, mcp=mcp), base_url="http://127.0.0.1:8000"), mcp


def test_company_search_returns_symbols_marks_added_and_caches(settings):
    reply = json.dumps({"status": "ok", "data": {"results": [
        {"symbol": "POLYCAB", "name": "Polycab India Ltd"},
        {"symbol": "bad symbol!", "name": "Junk"},
        {"symbol": "KEI", "name": "KEI Industries Ltd"},
    ]}})
    client, mcp = search_client(settings, reply)
    client.post("/api/stocks", json={"symbol": "KEI"})
    body = client.get("/api/companies/search", params={"q": "cab"}).json()
    assert body["available"] is True
    assert body["results"] == [
        {"symbol": "POLYCAB", "name": "Polycab India Ltd", "added": False},
        {"symbol": "KEI", "name": "KEI Industries Ltd", "added": True},
    ]
    client.get("/api/companies/search", params={"q": "CAB"})
    assert mcp.calls == 1                      # second lookup served from the cache


def test_company_search_without_data_tools_or_short_query(client, settings):
    assert client.get("/api/companies/search", params={"q": "poly"}).json() == {"results": [], "available": False}
    c2, mcp = search_client(settings, "{}")
    assert c2.get("/api/companies/search", params={"q": "p"}).json() == {"results": [], "available": True}
    assert mcp.calls == 0


def test_company_search_upstream_error_gives_empty_list(settings):
    client, _ = search_client(settings, json.dumps({"status": "error", "reason": "down"}))
    assert client.get("/api/companies/search", params={"q": "polycab"}).json() == {"results": [], "available": True}


class FakeMcp:
    status = "ready"

    def __init__(self, text):
        self.text, self.calls = text, 0

    def call(self, name, args, timeout=90):
        self.calls += 1
        return self.text, False


def search_client(settings, text):
    from fastapi.testclient import TestClient

    from app.main import create_app

    mcp = FakeMcp(text)
    return TestClient(create_app(settings, mcp=mcp), base_url="http://127.0.0.1:8000"), mcp


def test_company_search_returns_symbols_marks_added_and_caches(settings):
    reply = json.dumps({"status": "ok", "data": {"results": [
        {"symbol": "POLYCAB", "name": "Polycab India Ltd"},
        {"symbol": "bad symbol!", "name": "Junk"},
        {"symbol": "KEI", "name": "KEI Industries Ltd"},
    ]}})
    client, mcp = search_client(settings, reply)
    client.post("/api/stocks", json={"symbol": "KEI"})
    body = client.get("/api/companies/search", params={"q": "cab"}).json()
    assert body["available"] is True
    assert body["results"] == [
        {"symbol": "POLYCAB", "name": "Polycab India Ltd", "added": False},
        {"symbol": "KEI", "name": "KEI Industries Ltd", "added": True},
    ]
    client.get("/api/companies/search", params={"q": "CAB"})
    assert mcp.calls == 1                      # second lookup served from the cache


def test_company_search_without_data_tools_or_short_query(client, settings):
    assert client.get("/api/companies/search", params={"q": "poly"}).json() == {"results": [], "available": False}
    c2, mcp = search_client(settings, "{}")
    assert c2.get("/api/companies/search", params={"q": "p"}).json() == {"results": [], "available": True}
    assert mcp.calls == 0


def test_company_search_upstream_error_gives_empty_list(settings):
    client, _ = search_client(settings, json.dumps({"status": "error", "reason": "down"}))
    assert client.get("/api/companies/search", params={"q": "polycab"}).json() == {"results": [], "available": True}
