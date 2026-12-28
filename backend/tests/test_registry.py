import io
import json

import pytest

from app.agent.loop import run_agent
from app.agent.registry import SCREENER_TOOLS, ToolSession
from app.agent.tools import ToolError
from app.downloader import DownloadError
from app.mcp_bridge import McpUnavailable
from app.schemas import ChatMessage, ChatRequest
from tests.conftest import FakeLLM

DOC_URL = "https://www.bseindia.com/stockinfo/AnnPdfOpen.aspx?Pname=abc.pdf"


class FakeMcp:
    allow = SCREENER_TOOLS
    status = "ready"

    def __init__(self, replies=None):
        self.replies = replies or {}
        self.calls = []

    def specs(self):
        return [{"toolSpec": {"name": "get_document_list", "description": "d", "inputSchema": {"json": {"type": "object"}}}}]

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


def test_specs_include_native_download_and_mcp(session_factory):
    names = [s["toolSpec"]["name"] for s in session_factory(FakeMcp()).specs()]
    assert {"list_files", "read_pdf_pages", "download_document", "get_document_list"} <= set(names)
    assert "notebook_ai" not in names and "add_portfolio_stock" not in names


def test_mcp_result_is_returned_and_urls_become_downloadable(session_factory, ws):
    mcp = FakeMcp({"get_document_list": json.dumps({"status": "ok", "data": {"earnings_calls": [{"url": DOC_URL}]}})})
    s = session_factory(mcp)
    with pytest.raises(ToolError, match="did not come from"):
        s.run("download_document", DL)
    s.run("get_document_list", {"symbol": "POLYCAB"})
    out = s.run("download_document", DL)
    assert "Saved stocks/POLYCAB/sources/concalls/POLYCAB-concall-Oct-2026.pdf" in out
    assert (ws.root / "stocks/POLYCAB/sources/concalls/POLYCAB-concall-Oct-2026.pdf").exists()
    assert s.changed == ["stocks/POLYCAB/sources/concalls/POLYCAB-concall-Oct-2026.pdf"]


def test_user_supplied_url_is_allowed(session_factory):
    s = session_factory(user_text=f"please get {DOC_URL} for me")
    assert "Saved" in s.run("download_document", DL)


def test_existing_file_is_not_downloaded_again(session_factory):
    s = session_factory(user_text=DOC_URL)
    s.run("download_document", DL)
    again = s.run("download_document", DL)
    assert again.startswith("Already in the workspace")
    assert len(session_factory.fetch_calls) == 1


def test_download_budget_per_turn(session_factory):
    s = session_factory(user_text=DOC_URL)
    for label in ("a", "b", "c", "d", "e"):
        s.run("download_document", {**DL, "label": label})
    with pytest.raises(ToolError, match="Download limit"):
        s.run("download_document", {**DL, "label": "f"})


def test_unknown_stock_and_bad_kind(session_factory):
    s = session_factory(user_text=DOC_URL)
    with pytest.raises(ToolError, match="no stock folder"):
        s.run("download_document", {**DL, "stock": "NOPE"})
    with pytest.raises(ToolError, match="no stock folder"):
        s.run("download_document", {**DL, "stock": "../.."})
    with pytest.raises(ToolError, match="kind must be"):
        s.run("download_document", {**DL, "kind": "movie"})


def test_download_failure_is_a_tool_error_with_guidance(session_factory):
    def failing(url, max_bytes):
        raise DownloadError("The server answered HTTP 404. Ask the user to upload it.")

    s = session_factory(fetch=failing, user_text=DOC_URL)
    with pytest.raises(ToolError, match="Download failed: .*upload"):
        s.run("download_document", DL)


def test_unreadable_pdf_is_discarded(session_factory, ws):
    s = session_factory(fetch=lambda u, m: io.BytesIO(b"%PDF-1.4 garbage"), user_text=DOC_URL)
    with pytest.raises(ToolError, match="not a readable PDF"):
        s.run("download_document", DL)
    assert not list((ws.root / "stocks/POLYCAB/calls").glob("*.pdf"))


def test_mcp_error_envelope_becomes_tool_error(session_factory):
    mcp = FakeMcp({"get_financials": '{"status":"error","error":"company not found"}'})
    with pytest.raises(ToolError, match="company not found"):
        session_factory(mcp).run("get_financials", {"symbol": "ZZZ"})


def test_mcp_unavailable_becomes_tool_error(session_factory):
    mcp = FakeMcp({"get_financials": McpUnavailable("The data service is unavailable: boom.")})
    with pytest.raises(ToolError, match="data service"):
        session_factory(mcp).run("get_financials", {"symbol": "TCS"})


def test_no_mcp_means_screener_tools_are_unknown(session_factory):
    with pytest.raises(ToolError, match="Unknown tool"):
        session_factory(None).run("get_financials", {"symbol": "TCS"})


def test_agent_downloads_then_reads_and_reports_new_files(ws, settings, session_factory, make_pdf, tmp_path):
    mcp = FakeMcp({"get_document_list": json.dumps({"status": "ok", "data": {"earnings_calls": [{"url": DOC_URL}]}})})
    pdf_bytes = pdf_file(make_pdf, tmp_path)
    target = "stocks/POLYCAB/sources/concalls/POLYCAB-concall-Oct-2026.pdf"
    llm = FakeLLM([
        [{"toolUse": {"toolUseId": "1", "name": "get_document_list", "input": {"symbol": "POLYCAB"}}}],
        [{"toolUse": {"toolUseId": "2", "name": "download_document", "input": DL}}],
        [{"toolUse": {"toolUseId": "3", "name": "search_in_file", "input": {"path": target, "query": "revenue growth"}}}],
        [{"text": f"Guidance is 15 to 18 percent [{target} p.1]."}],
    ])
    req = ChatRequest(
        messages=[ChatMessage(role="user", text="What is the growth guidance?")],
        context={"stock": "POLYCAB"},
    )
    events = list(run_agent(ws, llm, settings, req, mcp, fetch=lambda u, m: io.BytesIO(pdf_bytes)))
    kinds = [e["type"] for e in events]
    assert kinds.count("tool_end") == 3 and all(e["ok"] for e in events if e["type"] == "tool_end")
    changed = next(e for e in events if e["type"] == "files_changed")
    assert changed["paths"] == [target]
    # the tool list the model saw includes the data tools and the downloader
    names = {t["toolSpec"]["name"] for t in llm.calls[0]["tools"] if "toolSpec" in t}
    assert {"download_document", "get_document_list", "read_pdf_pages"} <= names
    # tool schemas are identical across steps (keeps the prompt cache valid)
    assert llm.calls[0]["tools"] == llm.calls[3]["tools"]
