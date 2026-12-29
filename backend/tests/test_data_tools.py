import io
import json

import pytest

from app.agent.tools import ToolError
from app.downloader import DownloadError
from app.mcp_bridge import McpUnavailable
from tests.conftest import DL, DOC_URL, FakeMcp


def test_specs_include_native_download_and_mcp(session_factory):
    names = [s["toolSpec"]["name"] for s in session_factory(FakeMcp()).specs()]
    assert {"list_files", "read_file", "download_document", "get_document_list"} <= set(names)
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
