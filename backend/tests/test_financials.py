import pytest

from app import financials as fin
from app.agent.tools import ToolError, ToolSession


def pl(**extra):
    return {
        "years": ["Mar 2024", "Mar 2025", "Mar 2026"],
        "rows": [
            {"label": "Sales", "values": [34609.0, 40000.5, 45000.0]},
            {"label": "Sales growth", "values": [10.0, 15.6, 12.5]},                   # derived by the tool
            {"label": "Operating Profit", "values": [4686.0, None, 5200.0]},
            {"label": "OPM %", "values": [14.0, 13.5, 13.0]},
            {"label": "EPS in Rs", "values": [142.5, 150.25, 160.0]},
        ],
        "ttm": {"Sales": 47000.0, "Sales growth": 41.0, "Operating Profit": 5400.0, "OPM %": 14.0},
        **extra,
    }


def fake_call(overrides=None, failing=()):
    data = {
        "get_company_overview": {"key_ratios": {"Market Cap": 106906.0, "Stock P/E": 33.8, "Book Value": 869.0, "Dividend Yield": 0.66, "ROCE": 33.2, "ROE": 23.6, "Face Value": 10.0},
                                 "current_price": 7085.0, "52_week_high": 7900.0, "52_week_low": 5000.0},
        "get_quarterly_results": {"quarters": ["Jun 2026", "Sep 2026"], "rows": [
            {"label": "Sales", "values": [8000.0, 9000.0]}, {"label": "YoY Sales growth", "values": [20.0, 25.0]}, {"label": "OPM %", "values": [12.0, 14.0]}]},
        "balance_sheet": {"years": ["Mar 2025", "Sep 2026"], "rows": [{"label": "Reserves", "values": [9000.0, 9710.0]}, {"label": "Borrowings", "values": [200.0, 239.0]}]},
        "cash_flow": {"years": ["Mar 2025", "Mar 2026"], "rows": [
            {"label": "Cash from Operating Activity", "values": [3000.0, 3500.0]}, {"label": "Free Cash Flow", "values": [100.0, 200.0]},
            {"label": "CFO/EBITDA Share of operating profit", "values": [70.0, 80.0]}]},
        "ratios": {"years": ["Mar 2025", "Mar 2026"], "rows": [
            {"label": "Debtor Days", "values": [42.0, 48.0]}, {"label": "ROCE %", "values": [30.0, 33.0]},
            {"label": "Debt to equity", "values": [0.02, 0.03]}, {"label": "P/E (year-end)", "values": [40.0, 33.0]}],
            "row_sources": {"Debtor Days": "Screener.in ratios table", "ROCE %": "Screener.in ratios table", "Debt to equity": "computed", "P/E (year-end)": "computed"}},
        "get_shareholding_pattern": {"quarters": ["Jun 2026", "Sep 2026"], "rows": [
            {"label": "Promoters", "values": [61.46, 61.44]}, {"label": "No. of Shareholders", "values": [300000, 310000]}], "pledge": {"status": "not_flagged"}},
        "get_peer_comparison": {"peers": [{"Name": "KEI", "P/E": 30.1}, {"Name": "RR Kabel", "P/E": 41.0}]},
    }
    data["profit_loss"] = pl()
    data.update(overrides or {})

    def call(name, args):
        key = args.get("statement", name) if name == "get_financials" else name
        if key in failing:
            raise ValueError("Screener returned HTTP 405")
        return data[key]
    return call


@pytest.fixture
def stock(ws):
    ws.create_stock("POLYCAB")
    return ws


def read(ws):
    return (ws.root / "stocks/POLYCAB/financials/screener.md").read_text()


def test_number_formatting():
    assert [fin.fmt(v) for v in (34609.0, 33.8, 0.66, None, 7085, 1234.5, 142.5, -12.0, 0.0)] == ["34,609", "33.8", "0.66", "", "7,085", "1,234.5", "142.5", "-12", "0"]


def test_sections_follow_the_screener_page_order(stock):
    fin.refresh(stock, fake_call(), "POLYCAB", 10, today="2026-12-27")
    text = read(stock)
    positions = [text.index(f"## {name}") for name in fin.SECTIONS]
    assert positions == sorted(positions)
    assert text.startswith("# POLYCAB - Screener data") and "Fetched 2026-12-27" in text


def test_screener_rows_and_labels_are_kept_exactly(stock):
    fin.refresh(stock, fake_call(), "POLYCAB", 10)
    text = read(stock)
    assert "| Sales | 34,609 | 40,000.5 | 45,000 | 47,000 |" in text           # TTM column appended
    assert "| Operating Profit | 4,686 |  | 5,200 | 5,400 |" in text          # missing value stays blank
    assert "| EPS in Rs | 142.5 | 150.25 | 160 |  |" in text
    assert "| Market Cap ₹ Cr | 106,906 |" in text and "| Stock P/E | 33.8 |" in text
    assert "| Reserves | 9,000 | 9,710 |" in text and "| Debtor Days | 42 | 48 |" in text


def test_rows_the_tool_derived_are_left_out(stock):
    fin.refresh(stock, fake_call(), "POLYCAB", 10)
    text = read(stock)
    for derived in ("Sales growth", "YoY Sales growth", "Free Cash Flow", "CFO/EBITDA", "Debt to equity", "P/E (year-end)"):
        assert derived not in text, derived
    assert "ROCE %" in text and "Cash from Operating Activity" in text


def test_a_failed_section_keeps_the_previous_text_and_says_so(stock):
    fin.refresh(stock, fake_call(), "POLYCAB", 10, today="2026-12-01")
    r = fin.refresh(stock, fake_call(failing={"balance_sheet", "get_peer_comparison"}), "POLYCAB", 10, today="2026-12-27")
    assert set(r.failed) == {"Balance Sheet", "Peer comparison"} and len(r.fetched) == 6
    text = read(stock)
    assert "_Stale: not refreshed on 2026-12-27 (Screener returned HTTP 405)._" in text
    assert "| Reserves | 9,000 | 9,710 |" in text                              # old numbers are still there
    assert text.count("_Stale:") == 2
    fin.refresh(stock, fake_call(failing={"balance_sheet"}), "POLYCAB", 10, today="2027-01-05")
    assert read(stock).count("_Stale:") == 1                                   # notes do not pile up


def test_a_section_that_never_loaded_says_not_available(stock):
    fin.refresh(stock, fake_call(failing={"get_peer_comparison"}), "POLYCAB", 10)
    assert "Not available: Screener returned HTTP 405." in read(stock)


def test_peer_table_is_rendered_when_present(stock):
    fin.refresh(stock, fake_call(), "POLYCAB", 10)
    assert "| Name | P/E |" in read(stock) and "| RR Kabel | 41 |" in read(stock)


# ------------------------------------------------------------------ the tool
class FakeMcp:
    allow = set()
    status = "ready"

    def __init__(self, call):
        self._call = call
        self.names = []
        self.calls = []

    def specs(self):
        return []

    def call(self, name, args, timeout=90):
        import json
        self.names.append(name)
        self.calls.append((name, args, timeout))
        try:
            data = self._call(name, args)
        except ValueError as exc:
            return json.dumps({"status": "error", "reason": str(exc)}), False
        return json.dumps({"status": "ok", "data": data}), False


def test_tool_writes_the_file_and_reports_a_summary(stock, settings):
    s = ToolSession(stock, settings, FakeMcp(fake_call()))
    out = s.run("refresh_financials", {"stock": "polycab"})
    assert "8 of 8 sections fresh" in out and "do not retype" in out
    assert s.changed == ["stocks/POLYCAB/financials/screener.md"]
    assert "| Promoters | 61.46 | 61.44 |" in read(stock)


def test_tool_errors(stock, settings):
    with pytest.raises(ToolError, match="switched off"):
        ToolSession(stock, settings, None).run("refresh_financials", {"stock": "POLYCAB"})
    with pytest.raises(ToolError, match="no stock folder"):
        ToolSession(stock, settings, FakeMcp(fake_call())).run("refresh_financials", {"stock": "NOPE"})
    everything = {"get_company_overview", "get_quarterly_results", "profit_loss", "balance_sheet", "cash_flow", "ratios", "get_shareholding_pattern", "get_peer_comparison"}
    with pytest.raises(ToolError, match="Nothing could be fetched"):
        ToolSession(stock, settings, FakeMcp(fake_call(failing=everything))).run("refresh_financials", {"stock": "POLYCAB"})


def test_the_years_asked_for_and_the_timeout_come_from_settings(stock, settings):
    settings.screener_annual_years, settings.refresh_timeout_s = 4, 7
    mcp = FakeMcp(fake_call())
    ToolSession(stock, settings, mcp).run("refresh_financials", {"stock": "POLYCAB"})
    assert {args["years"] for name, args, _t in mcp.calls if name == "get_financials"} == {4}
    assert {timeout for _n, _a, timeout in mcp.calls} == {7}


# ------------------------------------------------------------------ the raw snapshot behind screener.md
def snapshot(ws):
    return fin.load_snapshot(ws, "POLYCAB")


def test_the_raw_data_is_kept_with_full_precision(stock):
    fin.refresh(stock, fake_call(), "POLYCAB", 10, today="2026-12-27")
    snap = snapshot(stock)
    assert snap["symbol"] == "POLYCAB" and snap["fetched"] == "2026-12-27" and snap["version"] == 1
    assert list(snap["sections"]) == fin.SECTIONS
    quarterly = snap["sections"]["Quarterly Results"]
    assert quarterly["stale"] is None and quarterly["fetched"] == "2026-12-27"
    call = quarterly["calls"][0]
    assert call["tool"] == "get_quarterly_results" and call["args"] == {"symbol": "POLYCAB"}
    assert call["data"]["quarters"] and isinstance(call["data"]["rows"][0]["values"][0], float)   # numbers stay numbers, not text


def test_the_snapshot_holds_every_call_that_made_a_section(stock):
    fin.refresh(stock, fake_call(), "POLYCAB", 4, today="2026-12-27")
    pl = snapshot(stock)["sections"]["Profit & Loss"]["calls"]
    assert [(c["tool"], c["args"]["statement"], c["args"]["years"]) for c in pl] == [("get_financials", "profit_loss", 4)]


def test_the_markdown_shows_what_the_snapshot_holds_except_rows_the_tool_derived(stock):
    fin.refresh(stock, fake_call(), "POLYCAB", 10, today="2026-12-27")
    labels = [row["label"] for row in snapshot(stock)["sections"]["Quarterly Results"]["calls"][0]["data"]["rows"]]
    text = read(stock)
    derived = [l for l in labels if fin.DERIVED_PL.search(l)]
    assert derived                                              # the data service did return growth rows ...
    assert all(l not in text for l in derived)                  # ... screener.md leaves them out ...
    assert all(l in text for l in labels if l not in derived)   # ... and shows everything else
    # the snapshot is the complete record, so code can use the rows the markdown hides


def test_a_failed_section_keeps_its_previous_raw_data_and_is_flagged(stock):
    fin.refresh(stock, fake_call(), "POLYCAB", 10, today="2026-12-01")
    before = snapshot(stock)["sections"]["Balance Sheet"]["calls"]
    fin.refresh(stock, fake_call(failing={"balance_sheet"}), "POLYCAB", 10, today="2026-12-27")
    snap = snapshot(stock)
    kept = snap["sections"]["Balance Sheet"]
    assert kept["calls"] == before and kept["fetched"] == "2026-12-01" and "405" in kept["stale"]
    assert snap["sections"]["Cash Flows"]["fetched"] == "2026-12-27" and snap["sections"]["Cash Flows"]["stale"] is None


def test_a_section_that_never_loaded_has_no_data_and_says_why(stock):
    fin.refresh(stock, fake_call(failing={"get_peer_comparison"}), "POLYCAB", 10, today="2026-12-27")
    peers = snapshot(stock)["sections"]["Peer comparison"]
    assert peers["calls"] == [] and peers["fetched"] is None and "405" in peers["stale"]


def test_the_snapshot_is_hidden_from_the_tree_and_the_ai(stock, settings):
    fin.refresh(stock, fake_call(), "POLYCAB", 10, today="2026-12-27")
    assert (stock.root / "stocks/POLYCAB/financials/.screener.json").is_file()
    assert ".screener.json" not in str(stock.tree())
    with pytest.raises(ToolError):
        ToolSession(stock, settings).run("read_file", {"path": "stocks/POLYCAB/financials/.screener.json"})


def test_a_missing_or_damaged_snapshot_reads_as_none(stock):
    assert fin.load_snapshot(stock, "POLYCAB") is None
    fin.snapshot_path(stock, "POLYCAB").write_text("{ not json")
    assert fin.load_snapshot(stock, "POLYCAB") is None
    fin.snapshot_path(stock, "POLYCAB").write_text('{"version": 99}')
    assert fin.load_snapshot(stock, "POLYCAB") is None


def test_the_tool_does_not_report_the_hidden_file_as_a_change(stock, settings):
    s = ToolSession(stock, settings, FakeMcp(fake_call()))
    s.run("refresh_financials", {"stock": "polycab"})
    assert s.changed == ["stocks/POLYCAB/financials/screener.md"]
