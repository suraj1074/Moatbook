import json

from app.company_search import CompanySearch
from app.mcp_bridge import McpUnavailable


class Mcp:
    status = "ready"

    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def call(self, name, args, timeout=None):
        self.calls.append((name, args, timeout))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply, False


def found(*symbols):
    return json.dumps({"status": "ok", "data": {"results": [{"symbol": s, "name": s.title()} for s in symbols]}})


def test_results_are_marked_added_and_junk_symbols_are_dropped(settings, ws):
    ws.create_stock("TCS")
    out = CompanySearch(settings).search("tata", Mcp(found("TCS", "INFY", "bad symbol!")), ws)
    assert out == {"results": [{"symbol": "TCS", "name": "Tcs", "added": True}, {"symbol": "INFY", "name": "Infy", "added": False}], "available": True}


def test_a_repeated_query_is_answered_from_the_cache(settings, ws):
    mcp, search = Mcp(found("TCS")), CompanySearch(settings)
    search.search("tata", mcp, ws)
    search.search("TATA ", mcp, ws)
    assert len(mcp.calls) == 1


def test_the_cache_size_comes_from_settings(settings, ws):
    settings.company_search_cache_size = 2
    mcp, search = Mcp(found("TCS")), CompanySearch(settings)
    for q in ("aa", "bb", "cc", "aa"):
        search.search(q, mcp, ws)
    assert len(mcp.calls) == 4          # "aa" was pushed out by "cc", so it is asked again


def test_the_number_of_results_and_the_timeout_come_from_settings(settings, ws):
    settings.company_search_max_results, settings.company_search_timeout_s = 2, 5
    mcp = Mcp(found("AAA", "BBB", "CCC"))
    out = CompanySearch(settings).search("abc", mcp, ws)
    assert [r["symbol"] for r in out["results"]] == ["AAA", "BBB"] and mcp.calls[0][2] == 5


def test_short_and_long_queries_are_not_sent(settings, ws):
    mcp, search = Mcp(found("TCS")), CompanySearch(settings)
    assert search.search("t", mcp, ws) == {"results": [], "available": True}
    assert search.search("x" * 61, mcp, ws) == {"results": [], "available": True}
    assert mcp.calls == []


def test_an_unavailable_service_says_so_and_is_not_cached(settings, ws):
    search = CompanySearch(settings)
    assert search.search("tata", None, ws) == {"results": [], "available": False}
    down = Mcp(McpUnavailable("down"))
    assert search.search("tata", down, ws) == {"results": [], "available": False}
    assert search.search("tata", Mcp(found("TCS")), ws)["available"] is True


def test_each_app_has_its_own_cache(settings, ws):
    mcp = Mcp(found("TCS"))
    CompanySearch(settings).search("tata", mcp, ws)
    CompanySearch(settings).search("tata", mcp, ws)
    assert len(mcp.calls) == 2
