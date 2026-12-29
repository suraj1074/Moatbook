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
