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


# ------------------------------------------------------------------ search_documents: one query over all of a company's files
def search_all(ws, settings, query, **kwargs):
    return ToolSession(ws, settings).run("search_documents", {"stock": "TCS", "query": query, **kwargs})


@pytest.fixture
def stock2(stock, make_pdf):
    make_pdf(stock.root / "stocks/TCS/sources/concalls/call.pdf", ["opening remarks", "capex capex capex guidance", "questions"])
    (stock.root / "stocks/TCS/research/capex-note.md").write_text("intro\nCapex looks heavy\n")
    (stock.root / "stocks/TCS/.hidden.md").write_text("capex")
    (stock.root / "stocks/TCS/sources/.downloads.json").write_text('{"capex": 1}')
    (stock.root / "stocks/TCS/sources/data.xlsx").write_bytes(b"capex")
    return stock


def test_one_query_finds_the_matching_pages_and_lines_across_files_best_first(stock2, settings):
    out = search_all(stock2, settings, "capex").splitlines()
    assert out[0] == "'capex' matches in 2 of 6 file(s). Best files first:"
    assert out[1] == "stocks/TCS/sources/concalls/call.pdf: 1 page(s) match of 3"
    assert out[2].startswith("  p.2 (3x): ...capex capex capex guidance...")
    assert out[3] == "stocks/TCS/research/capex-note.md: 1 line(s) match"
    assert out[4] == "  L2: Capex looks heavy"
    assert out[-1].startswith("Read the pages with read_file")


def test_hidden_files_and_types_that_cannot_be_searched_are_left_out(stock2, settings):
    assert "hidden" not in search_all(stock2, settings, "capex") and "xlsx" not in search_all(stock2, settings, "capex")


def test_folder_narrows_the_search(stock2, settings):
    out = search_all(stock2, settings, "capex", folder="research")
    assert "'capex' matches in 1 of 2 file(s)" in out and "call.pdf" not in out


def test_a_folder_outside_the_stock_or_that_is_not_a_folder_is_refused(stock2, settings):
    for bad in ("../INFY", "research/capex-note.md", "nothing-here"):
        with pytest.raises(ToolError):
            search_all(stock2, settings, "capex", folder=bad)


def test_no_match_unknown_stock_and_blank_query(stock2, settings):
    assert search_all(stock2, settings, "zzzz") == "No match for 'zzzz' in 6 file(s)."
    with pytest.raises(ToolError, match="no stock folder"):
        ToolSession(stock2, settings).run("search_documents", {"stock": "NOPE", "query": "x"})
    with pytest.raises(ToolError, match="query is empty"):
        search_all(stock2, settings, " ")


def test_max_hits_limits_what_is_shown_in_all(stock2, settings):
    out = search_all(stock2, settings, "capex", max_hits=1)
    assert "capex-note.md" not in out.split("more file(s)")[0] and "1 more file(s) match" in out


def test_too_many_files_are_cut_with_a_note_and_a_file_that_fails_is_reported(stock2, settings):
    settings.tool_max_search_files = 1
    assert "Only the first 1 of 6 files were searched" in search_all(stock2, settings, "capex")
    settings.tool_max_search_files = 40
    (stock2.root / "stocks/TCS/sources/broken.pdf").write_bytes(b"not a pdf")
    assert "broken.pdf could not be searched" in search_all(stock2, settings, "capex")


def test_the_backend_chosen_in_settings_is_used_for_every_file(stock2, settings, monkeypatch):
    asked = []
    class Semantic:
        def __init__(self, settings):
            pass
        def search(self, path, query, max_hits):
            asked.append(path.name)
            return SearchResult([Hit("p.1", "meaning")], matches=1, unit="page", searched=1)
    monkeypatch.setitem(BACKENDS, "semantic", Semantic)
    settings.search_backend = "semantic"
    out = search_all(stock2, settings, "profitability")
    assert sorted(asked) == ["a.pdf", "call.pdf", "capex-note.md", "n.md", "thesis.md", "tracking.md"] and "'profitability' matches in 6 of 6 file(s)" in out
