import io
import json

import pytest

from app.agent.tools import ToolError
from app.downloader import DownloadError, Fetched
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
    s = session_factory(user_message=f"please get {DOC_URL} for me")
    assert "Saved" in s.run("download_document", DL)


def test_the_same_link_is_not_downloaded_again(session_factory):
    s = session_factory(user_message=DOC_URL)
    s.run("download_document", DL)
    again = s.run("download_document", {**DL, "label": "another-name"})
    assert again.startswith("Already in the workspace") and "saved from this link before" in again
    assert len(session_factory.fetch_calls) == 1


def test_the_same_link_in_a_later_conversation_is_not_downloaded_again(session_factory):
    session_factory(user_message=DOC_URL).run("download_document", DL)
    later = session_factory(user_message=DOC_URL + "#page=3")   # a new chat message, a new session, a link with a fragment
    assert later.run("download_document", DL).startswith("Already in the workspace")
    assert len(session_factory.fetch_calls) == 1


def test_the_same_content_from_another_link_is_not_saved_twice(session_factory, ws):
    other = "https://www.bseindia.com/stockinfo/AnnPdfOpen.aspx?Pname=copy.pdf"
    s = session_factory(user_message=f"{DOC_URL} {other}")
    s.run("download_document", DL)
    again = s.run("download_document", {**DL, "url": other, "label": "Q2FY27"})
    assert again.startswith("Already in the workspace") and "same content" in again
    assert len(list((ws.root / "stocks/POLYCAB/sources/concalls").glob("*.pdf"))) == 1


def test_a_file_the_user_added_by_hand_is_recognised_by_its_content(session_factory, ws):
    first = session_factory(user_message=DOC_URL)
    first.run("download_document", DL)
    saved = ws.root / "stocks/POLYCAB/sources/concalls/POLYCAB-concall-Oct-2026.pdf"
    mine = ws.root / "stocks/POLYCAB/sources/other/my-copy.pdf"
    saved.rename(mine)                                              # as if the user had put the file there themselves
    (ws.root / "stocks/POLYCAB/sources/.downloads.json").unlink()   # and we had no record of it
    other = "https://www.bseindia.com/stockinfo/AnnPdfOpen.aspx?Pname=again.pdf"
    out = session_factory(user_message=other).run("download_document", {**DL, "url": other, "label": "again"})
    assert "same content" in out and "my-copy.pdf" in out


def test_the_download_record_is_hidden_from_the_tree_and_from_the_ai(session_factory, ws):
    session_factory(user_message=DOC_URL).run("download_document", DL)
    record = ws.root / "stocks/POLYCAB/sources/.downloads.json"
    assert record.is_file()
    assert ".downloads.json" not in str(ws.tree())
    with pytest.raises(ToolError):
        session_factory().run("read_file", {"path": "stocks/POLYCAB/sources/.downloads.json"})


def test_a_deleted_file_is_downloaded_again(session_factory, ws):
    s = session_factory(user_message=DOC_URL)
    s.run("download_document", DL)
    (ws.root / "stocks/POLYCAB/sources/concalls/POLYCAB-concall-Oct-2026.pdf").unlink()
    assert "Saved" in session_factory(user_message=DOC_URL).run("download_document", DL)
    assert len(session_factory.fetch_calls) == 2


def test_download_budget_per_turn(session_factory):
    urls = [f"{DOC_URL}&n={i}" for i in range(6)]
    s = session_factory(user_message=" ".join(urls))
    for i, url in enumerate(urls[:5]):
        s.run("download_document", {**DL, "url": url, "label": f"l{i}"})
    with pytest.raises(ToolError, match="Download limit"):
        s.run("download_document", {**DL, "url": urls[5], "label": "l5"})


def test_unknown_stock_and_bad_kind(session_factory):
    s = session_factory(user_message=DOC_URL)
    with pytest.raises(ToolError, match="no stock folder"):
        s.run("download_document", {**DL, "stock": "NOPE"})
    with pytest.raises(ToolError, match="no stock folder"):
        s.run("download_document", {**DL, "stock": "../.."})
    with pytest.raises(ToolError, match="kind must be"):
        s.run("download_document", {**DL, "kind": "movie"})


def test_download_failure_is_a_tool_error_with_guidance(session_factory):
    def failing(url, max_bytes, allow_html):
        raise DownloadError("The server answered HTTP 404. Ask the user to upload it.")

    s = session_factory(fetch=failing, user_message=DOC_URL)
    with pytest.raises(ToolError, match="Download failed: .*upload"):
        s.run("download_document", DL)


def test_unreadable_pdf_is_discarded(session_factory, ws):
    s = session_factory(fetch=lambda u, m, html: Fetched(io.BytesIO(b"%PDF-1.4 garbage"), "pdf", u), user_message=DOC_URL)
    with pytest.raises(ToolError, match="not a readable PDF"):
        s.run("download_document", DL)
    assert not list((ws.root / "stocks/POLYCAB/calls").glob("*.pdf"))


def test_mcp_error_envelope_becomes_tool_error(session_factory):
    mcp = FakeMcp({"analyze_red_flags": '{"status":"error","error":"company not found"}'})
    with pytest.raises(ToolError, match="company not found"):
        session_factory(mcp).run("analyze_red_flags", {"symbol": "ZZZ"})


def test_mcp_unavailable_becomes_tool_error(session_factory):
    mcp = FakeMcp({"analyze_red_flags": McpUnavailable("The data service is unavailable: boom.")})
    with pytest.raises(ToolError, match="data service"):
        session_factory(mcp).run("analyze_red_flags", {"symbol": "TCS"})


def test_no_mcp_means_screener_tools_are_unknown(session_factory):
    with pytest.raises(ToolError, match="Unknown tool"):
        session_factory(None).run("analyze_red_flags", {"symbol": "TCS"})


# ------------------------------------------------------------------ credit ratings as web pages
RATING_URL = "https://www.icra.in/Rationale/ShowRationaleReport/?Id=1"
RATING = {"url": RATING_URL, "stock": "POLYCAB", "kind": "credit_rating", "label": "ICRA-Sep-2026"}


def rating_page(text="<p>" + "ICRA has reaffirmed the long-term rating of Polycab at AA+/Stable. " * 8 + "</p>"):
    return f"<html><head><title>Rating Rationale</title></head><body><nav>Menu</nav><h1>Polycab India</h1>{text}</body></html>".encode()


def page_fetch(body):
    return lambda url, max_bytes, allow_html: Fetched(io.BytesIO(body), "html", url)


def test_a_credit_rating_page_is_saved_as_readable_text(session_factory, ws):
    s = session_factory(fetch=page_fetch(rating_page()), user_message=RATING_URL)
    out = s.run("download_document", RATING)
    path = "stocks/POLYCAB/sources/credit-ratings/POLYCAB-rating-ICRA-Sep-2026.md"
    assert out.startswith(f"Saved {path}") and "web page saved as text" in out
    text = (ws.root / path).read_text()
    assert "# Rating Rationale" in text and f"Source: {RATING_URL}" in text and "AA+/Stable" in text and "Menu" not in text
    assert "AA+/Stable" in s.run("read_file", {"path": path})                   # the model can read it like any document
    assert "AA+/Stable" in s.run("search_in_file", {"path": path, "query": "reaffirmed"})


def test_a_credit_rating_pdf_goes_to_the_same_folder(session_factory, ws):
    out = session_factory(user_message=DOC_URL).run("download_document", {**DL, "kind": "credit_rating", "label": "CRISIL"})
    assert "sources/credit-ratings/POLYCAB-rating-CRISIL.pdf" in out and "pages" in out


def test_a_page_with_no_text_is_not_saved(session_factory, ws):
    s = session_factory(fetch=page_fetch(rating_page(text="<p>Loading...</p>")), user_message=RATING_URL)
    with pytest.raises(ToolError, match="almost no readable text"):
        s.run("download_document", RATING)
    assert not list((ws.root / "stocks/POLYCAB/sources").rglob("*.md"))


def test_the_download_tool_description_offers_the_new_kind_and_says_pages_are_allowed(session_factory):
    spec = next(s for s in session_factory(FakeMcp()).specs() if s["toolSpec"]["name"] == "download_document")["toolSpec"]
    assert "credit_rating" in spec["inputSchema"]["json"]["properties"]["kind"]["enum"]
    assert "web page" in spec["description"] and "not downloaded again" in spec["description"]


# ------------------------------------------------------------------ what the model is offered
def test_data_the_app_writes_into_screener_md_is_not_offered_as_tools(session_factory):
    names = {s["toolSpec"]["name"] for s in session_factory(FakeMcp()).specs()}
    assert {"get_quarterly_results", "get_financials", "get_shareholding_pattern", "get_peer_comparison"}.isdisjoint(names)
    assert {"get_company_overview", "get_company_announcements", "analyze_red_flags", "search_company"} <= names
    with pytest.raises(ToolError, match="Unknown tool"):
        session_factory(FakeMcp()).run("get_financials", {"symbol": "TCS"})


def test_the_app_can_still_call_those_tools_itself():
    from app.agent.tools.screener import SCREENER_TOOLS, USED_BY_THE_APP
    assert USED_BY_THE_APP <= SCREENER_TOOLS    # the bridge allows them, so refresh_financials can call them
