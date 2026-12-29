import pytest

from app.agent.tools import ToolError, ToolSession
from app.agent.tools.search import BACKENDS, Hit, SearchResult, make_backend
from app.agent.tools.search.keyword import KeywordSearch


def search(ws, settings, path, query, **kwargs):
    return ToolSession(ws, settings).run("search_in_file", {"path": path, "query": query, **kwargs})


@pytest.fixture
def stock(ws, make_pdf):
    ws.create_stock("TCS")
    make_pdf(ws.root / "stocks/TCS/sources/a.pdf", ["intro page", "Net interest margin was 3.4 percent", "net interest margin first, then net interest margin again"])
    (ws.root / "stocks/TCS/research/n.md").write_text("one\nGNPA improved\nthree")
    return ws


# ------------------------------------------------------------------ the keyword backend
def test_a_pdf_search_ranks_pages_by_how_often_the_phrase_occurs(stock, settings):
    out = search(stock, settings, "stocks/TCS/sources/a.pdf", "net interest margin")
    lines = out.splitlines()
    assert lines[0] == "2 page(s) match 'net interest margin' in stocks/TCS/sources/a.pdf (3 pages). Best matches:"
    assert lines[1].startswith("p.3 (2x): ...") and lines[2].startswith("p.2 (1x): ...")


def test_a_page_with_all_the_words_but_not_the_phrase_still_matches(stock, settings):
    out = search(stock, settings, "stocks/TCS/sources/a.pdf", "percent margin")
    assert out.splitlines()[1].startswith("p.2 (1x)")


def test_a_text_search_lists_matching_lines(stock, settings):
    assert search(stock, settings, "stocks/TCS/research/n.md", "gnpa").splitlines() == [
        "1 line(s) match 'gnpa' in stocks/TCS/research/n.md:",
        "L2: GNPA improved",
    ]


def test_no_match_says_so_and_a_blank_query_is_refused(stock, settings):
    assert "No match for 'zzz' in stocks/TCS/sources/a.pdf (3 pages)." == search(stock, settings, "stocks/TCS/sources/a.pdf", "zzz")
    with pytest.raises(ToolError, match="query is empty"):
        search(stock, settings, "stocks/TCS/research/n.md", "  ")


def test_a_file_type_that_cannot_be_searched_is_refused(stock, settings):
    (stock.root / "stocks/TCS/sources/data.xlsx").write_bytes(b"x")
    with pytest.raises(ToolError):
        KeywordSearch(settings).search(stock.root / "stocks/TCS/sources/data.xlsx", "x", 5)


# ------------------------------------------------------------------ choosing and replacing the backend
def test_the_keyword_backend_is_the_default(settings):
    assert settings.search_backend == "keyword" and isinstance(make_backend(settings), KeywordSearch)


def test_an_unknown_backend_names_the_options(settings):
    settings.search_backend = "embedding"
    with pytest.raises(ToolError, match="Unknown search backend 'embedding'. Available: keyword"):
        make_backend(settings)


def test_a_new_backend_is_one_registry_entry_and_nothing_else_changes(stock, settings, monkeypatch):
    asked = []

    class Semantic:
        def __init__(self, settings):
            pass

        def search(self, path, query, max_hits):
            asked.append((path.name, query, max_hits))
            return SearchResult([Hit("p.3", "meaning, not words")], matches=1, unit="page", searched=3)

    monkeypatch.setitem(BACKENDS, "semantic", Semantic)
    settings.search_backend = "semantic"
    session = ToolSession(stock, settings)
    spec_before = [s for s in session.specs() if s["toolSpec"]["name"] == "search_in_file"]
    out = session.run("search_in_file", {"path": "stocks/TCS/sources/a.pdf", "query": "profitability", "max_hits": 4})
    assert out.splitlines() == ["1 page(s) match 'profitability' in stocks/TCS/sources/a.pdf (3 pages). Best matches:", "p.3: ...meaning, not words..."]
    assert asked == [("a.pdf", "profitability", 4)]
    settings.search_backend = "keyword"
    assert spec_before == [s for s in ToolSession(stock, settings).specs() if s["toolSpec"]["name"] == "search_in_file"]   # the model sees the same tool


def test_a_text_file_over_the_size_limit_is_refused_before_any_backend_runs(stock, settings, monkeypatch):
    class Boom:
        def __init__(self, settings):
            pass

        def search(self, *args):
            raise AssertionError("the backend should not run")

    monkeypatch.setitem(BACKENDS, "boom", Boom)
    settings.search_backend, settings.tool_max_file_mb = "boom", 1
    (stock.root / "stocks/TCS/research/big.csv").write_text("x" * 1_200_000)
    with pytest.raises(ToolError, match="over the 1 MB limit"):
        search(stock, settings, "stocks/TCS/research/big.csv", "x")
