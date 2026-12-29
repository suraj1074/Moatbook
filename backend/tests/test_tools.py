import pytest

from app.agent import tools
from app.agent.tools import ToolError, list_files, read_file, read_pdf_pages, run_tool, search_in_file, tool_specs


def test_list_files_and_sandbox(ws, settings):
    ws.create_stock("TCS")
    out = list_files(ws, settings, "stocks/TCS")
    assert "stocks/TCS/thesis.md" in out and "stocks/TCS/sources/" in out
    with pytest.raises(ToolError):
        list_files(ws, settings, "../")


def test_read_file_ranges_and_pdf_guard(ws, make_pdf, settings):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/research/n.md").write_text("a\nb\nc\nd")
    assert "2: b\n3: c" in read_file(ws, settings, "stocks/TCS/research/n.md", 2, 3)
    make_pdf(ws.root / "stocks/TCS/sources/a.pdf", ["x"])
    with pytest.raises(ToolError, match="PDF"):
        read_file(ws, settings, "stocks/TCS/sources/a.pdf")


def test_read_pdf_pages_and_search(ws, make_pdf, settings):
    ws.create_stock("TCS")
    pdf = ws.root / "stocks/TCS/sources/a.pdf"
    make_pdf(pdf, ["intro page", "Net interest margin was 3.4 percent", "closing page"])
    out = read_pdf_pages(ws, settings, "stocks/TCS/sources/a.pdf", 2, 3)
    assert "pages 2-3 of 3" in out and "--- page 2 ---" in out and "3.4 percent" in out
    hits = search_in_file(ws, settings, "stocks/TCS/sources/a.pdf", "net interest margin")
    assert hits.splitlines()[1].startswith("p.2")
    assert "No match" in search_in_file(ws, settings, "stocks/TCS/sources/a.pdf", "nonexistent phrase")
    with pytest.raises(ToolError, match="only 3 pages"):
        read_pdf_pages(ws, settings, "stocks/TCS/sources/a.pdf", 9)


def test_search_text_file(ws, settings):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/thesis.md").write_text("one\nGNPA improved\nthree")
    assert "L2: GNPA improved" in search_in_file(ws, settings, "stocks/TCS/thesis.md", "gnpa")


def test_corrupt_pdf_is_a_tool_error(ws, settings):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/sources/bad.pdf").write_bytes(b"not a pdf")
    with pytest.raises(ToolError):
        read_pdf_pages(ws, settings, "stocks/TCS/sources/bad.pdf")


def test_unknown_tool_and_bad_args(ws, settings):
    with pytest.raises(ToolError):
        run_tool(ws, settings, "rm_rf", {})
    with pytest.raises(ToolError):
        run_tool(ws, settings, "read_file", {"nope": 1})


# ------------------------------------------------------------------ limits come from settings
def test_a_long_result_is_cut_at_the_configured_length(ws, settings):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/research/n.md").write_text("\n".join(f"line {i}" for i in range(100)))
    settings.tool_max_chars = 80
    assert "truncated at 80 characters" in read_file(ws, settings, "stocks/TCS/research/n.md")


def test_pdf_pages_per_call_are_capped_by_settings(ws, settings, make_pdf):
    ws.create_stock("TCS")
    make_pdf(ws.root / "stocks/TCS/sources/a.pdf", [f"page {i}" for i in range(1, 8)])
    settings.tool_max_pdf_pages = 2
    out = read_pdf_pages(ws, settings, "stocks/TCS/sources/a.pdf", 1, 7)
    assert "pages 1-2 of 7" in out and "--- page 3 ---" not in out


def test_listing_and_search_hits_are_capped_by_settings(ws, settings):
    ws.create_stock("TCS")
    for i in range(5):
        (ws.root / f"stocks/TCS/research/n{i}.md").write_text("match\n" * 5)
    settings.tool_max_list_entries = 2
    assert "... and 3 more" in list_files(ws, settings, "stocks/TCS/research")
    settings.tool_max_search_hits = 3
    out = search_in_file(ws, settings, "stocks/TCS/research/n0.md", "match", max_hits=20)
    assert len([l for l in out.splitlines() if l.startswith("L")]) == 3


def test_the_pdf_text_cache_holds_only_the_configured_number_of_documents(ws, settings, make_pdf):
    ws.create_stock("TCS")
    settings.pdf_cache_size = 1
    tools._PDF_CACHE.clear()
    for name in ("a", "b", "c"):
        make_pdf(ws.root / f"stocks/TCS/sources/{name}.pdf", [name])
        read_pdf_pages(ws, settings, f"stocks/TCS/sources/{name}.pdf")
    assert len(tools._PDF_CACHE) == 1


def test_the_tool_descriptions_state_the_configured_limits(settings):
    settings.tool_max_pdf_pages, settings.tool_max_search_hits = 3, 7
    text = str(tool_specs(settings))
    assert "at most 3 pages per call" in text and "max 7" in text


# ------------------------------------------------------------------ bad input, big files, defaults, threads
def test_a_bad_number_gets_a_helpful_message(ws, settings, make_pdf):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/research/n.md").write_text("a\nb")
    make_pdf(ws.root / "stocks/TCS/sources/a.pdf", ["x"])
    with pytest.raises(ToolError, match="start_page must be a whole number, not 'abc'"):
        run_tool(ws, settings, "read_pdf_pages", {"path": "stocks/TCS/sources/a.pdf", "start_page": "abc"})
    with pytest.raises(ToolError, match="end_line must be a whole number"):
        run_tool(ws, settings, "read_file", {"path": "stocks/TCS/research/n.md", "end_line": "x"})
    with pytest.raises(ToolError, match="max_hits must be a whole number"):
        run_tool(ws, settings, "search_in_file", {"path": "stocks/TCS/research/n.md", "query": "a", "max_hits": "many"})
    assert "2: b" in run_tool(ws, settings, "read_file", {"path": "stocks/TCS/research/n.md", "start_line": "2"})   # "2" is fine


def test_a_text_file_over_the_size_limit_is_refused(ws, settings):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/research/big.csv").write_text("x" * 1_200_000)
    settings.tool_max_file_mb = 1
    with pytest.raises(ToolError, match="over the 1 MB limit"):
        read_file(ws, settings, "stocks/TCS/research/big.csv")
    with pytest.raises(ToolError, match="over the 1 MB limit"):
        search_in_file(ws, settings, "stocks/TCS/research/big.csv", "x")


def test_defaults_for_pages_and_hits_come_from_settings(ws, settings, make_pdf):
    ws.create_stock("TCS")
    make_pdf(ws.root / "stocks/TCS/sources/a.pdf", [f"match {i}" for i in range(1, 9)])
    settings.tool_default_pdf_pages = 2
    assert "pages 1-2 of 8" in read_pdf_pages(ws, settings, "stocks/TCS/sources/a.pdf")
    settings.tool_default_search_hits = 3
    hits = search_in_file(ws, settings, "stocks/TCS/sources/a.pdf", "match")
    assert len([l for l in hits.splitlines() if l.startswith("p.")]) == 3
    assert "Default start_page + 1" in str(tool_specs(settings)) and "Default 3" in str(tool_specs(settings))


def test_the_pdf_cache_survives_many_threads(ws, settings, make_pdf):
    from concurrent.futures import ThreadPoolExecutor
    ws.create_stock("TCS")
    settings.pdf_cache_size = 2
    names = [f"stocks/TCS/sources/{i}.pdf" for i in range(6)]
    for n in names:
        make_pdf(ws.root / n, [n])
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda n: read_pdf_pages(ws, settings, n), names * 10))
    assert all("page 1" in r for r in results) and len(tools._PDF_CACHE) <= 2
