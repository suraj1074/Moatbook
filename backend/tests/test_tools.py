import pytest


from app.agent.tools import catalog, pdf


from app.agent.tools import Tool, ToolError, ToolSession


from app.agent.tools.base import tool_spec


from app.agent.tools.catalog import static_tools


from app.agent.tools.files import ReadFile, list_files, read_file


def run_tool(ws, settings, name, args):
    return ToolSession(ws, settings).run(name, args)


def search_in_file(ws, settings, path, query, **kwargs):
    return run_tool(ws, settings, "search_in_file", {"path": path, "query": query, **kwargs})


def tool_specs(settings):
    return [t.spec(settings) for t in static_tools()]


def test_list_files_and_sandbox(ws, settings):
    ws.create_stock("TCS")
    out = list_files(ws, settings, "stocks/TCS")
    assert "stocks/TCS/thesis.md" in out and "stocks/TCS/sources/" in out
    with pytest.raises(ToolError):
        list_files(ws, settings, "../")


def test_read_a_pdf_page_range_and_search_it(ws, make_pdf, settings):
    ws.create_stock("TCS")
    pdf = ws.root / "stocks/TCS/sources/a.pdf"
    make_pdf(pdf, ["intro page", "Net interest margin was 3.4 percent", "closing page"])
    out = read_file(ws, settings, "stocks/TCS/sources/a.pdf", 2, 3)
    assert "pages 2-3 of 3" in out and "--- page 2 ---" in out and "3.4 percent" in out
    hits = search_in_file(ws, settings, "stocks/TCS/sources/a.pdf", "net interest margin")
    assert hits.splitlines()[1].startswith("p.2")
    assert "No match" in search_in_file(ws, settings, "stocks/TCS/sources/a.pdf", "nonexistent phrase")
    with pytest.raises(ToolError, match="only 3 pages"):
        read_file(ws, settings, "stocks/TCS/sources/a.pdf", 9)


def test_search_text_file(ws, settings):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/thesis.md").write_text("one\nGNPA improved\nthree")
    assert "L2: GNPA improved" in search_in_file(ws, settings, "stocks/TCS/thesis.md", "gnpa")


def test_corrupt_pdf_is_a_tool_error(ws, settings):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/sources/bad.pdf").write_bytes(b"not a pdf")
    with pytest.raises(ToolError):
        read_file(ws, settings, "stocks/TCS/sources/bad.pdf")


def test_unknown_tool_and_bad_args(ws, settings):
    with pytest.raises(ToolError):
        run_tool(ws, settings, "rm_rf", {})
    with pytest.raises(ToolError):
        run_tool(ws, settings, "read_file", {"nope": 1})


def test_a_long_result_is_cut_at_the_configured_length(ws, settings):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/research/n.md").write_text("\n".join(f"line {i}" for i in range(100)))
    settings.tool_max_chars = 80
    assert "truncated at 80 characters" in read_file(ws, settings, "stocks/TCS/research/n.md")


def test_pdf_pages_per_call_are_capped_by_settings(ws, settings, make_pdf):
    ws.create_stock("TCS")
    make_pdf(ws.root / "stocks/TCS/sources/a.pdf", [f"page {i}" for i in range(1, 8)])
    settings.tool_max_pdf_pages = 2
    out = read_file(ws, settings, "stocks/TCS/sources/a.pdf", 1, 7)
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
    pdf._PDF_CACHE.clear()
    for name in ("a", "b", "c"):
        make_pdf(ws.root / f"stocks/TCS/sources/{name}.pdf", [name])
        read_file(ws, settings, f"stocks/TCS/sources/{name}.pdf")
    assert len(pdf._PDF_CACHE) == 1


def test_the_tool_descriptions_state_the_configured_limits(settings):
    settings.tool_max_pdf_pages, settings.tool_max_search_hits = 3, 7
    text = str(tool_specs(settings))
    assert "at most 3 pages per call" in text and "max 7" in text


def test_a_bad_number_gets_a_helpful_message(ws, settings, make_pdf):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/research/n.md").write_text("a\nb")
    make_pdf(ws.root / "stocks/TCS/sources/a.pdf", ["x"])
    with pytest.raises(ToolError, match="start must be a whole number, not 'abc'"):
        run_tool(ws, settings, "read_file", {"path": "stocks/TCS/sources/a.pdf", "start": "abc"})
    with pytest.raises(ToolError, match="end must be a whole number"):
        run_tool(ws, settings, "read_file", {"path": "stocks/TCS/research/n.md", "end": "x"})
    with pytest.raises(ToolError, match="max_hits must be a whole number"):
        run_tool(ws, settings, "search_in_file", {"path": "stocks/TCS/research/n.md", "query": "a", "max_hits": "many"})
    assert "2: b" in run_tool(ws, settings, "read_file", {"path": "stocks/TCS/research/n.md", "start": "2"})   # "2" is fine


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
    assert "pages 1-2 of 8" in read_file(ws, settings, "stocks/TCS/sources/a.pdf")
    settings.tool_default_search_hits = 3
    hits = search_in_file(ws, settings, "stocks/TCS/sources/a.pdf", "match")
    assert len([l for l in hits.splitlines() if l.startswith("p.")]) == 3
    assert "start + 1" in str(tool_specs(settings)) and "Default 3" in str(tool_specs(settings))


def test_the_pdf_cache_survives_many_threads(ws, settings, make_pdf):
    from concurrent.futures import ThreadPoolExecutor
    ws.create_stock("TCS")
    settings.pdf_cache_size = 2
    names = [f"stocks/TCS/sources/{i}.pdf" for i in range(6)]
    for n in names:
        make_pdf(ws.root / n, [n])
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda n: read_file(ws, settings, n), names * 10))
    assert all("page 1" in r for r in results) and len(pdf._PDF_CACHE) <= 2


def test_every_tool_has_a_unique_name_and_a_spec_that_carries_it(settings):
    tools = static_tools()
    names = [t.name for t in tools]
    assert len(names) == len(set(names))
    assert all(t.spec(settings)["toolSpec"]["name"] == t.name for t in tools)


def test_the_session_offers_exactly_the_catalog(ws, settings):
    offered = [spec["toolSpec"]["name"] for spec in ToolSession(ws, settings).specs()]
    assert offered == [t.name for t in static_tools()]


def test_adding_a_tool_is_one_catalog_entry(ws, settings, monkeypatch):
    class Shout(Tool):
        name = "shout"

        def spec(self, settings):
            return tool_spec("shout", "Say it loudly.", {"text": {"type": "string"}}, ["text"])

        def run(self, ctx, args):
            return self._shout(**args)

        @staticmethod
        def _shout(text):
            if not text:
                raise ToolError("nothing to shout")
            return text.upper()

    real = catalog.static_tools
    monkeypatch.setattr(catalog, "static_tools", lambda: [*real(), Shout()])
    session = ToolSession(ws, settings)
    assert "shout" in [s["toolSpec"]["name"] for s in session.specs()]
    assert session.run("shout", {"text": "hi"}) == "HI"
    with pytest.raises(ToolError, match="nothing to shout"):
        session.run("shout", {"text": ""})                    # a tool's own error reaches the model as it is
    with pytest.raises(ToolError, match="Bad arguments for shout"):
        session.run("shout", {"wrong": 1})                    # so does a call with the wrong arguments


# ------------------------------------------------------------------ one tool reads text and PDFs
def test_read_file_reads_text_by_line_and_refuses_other_types(ws, settings):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/research/n.md").write_text("a\nb\nc\nd")
    assert "2: b\n3: c" in read_file(ws, settings, "stocks/TCS/research/n.md", 2, 3)
    assert "lines 1-4 of 4" in read_file(ws, settings, "stocks/TCS/research/n.md")
    (ws.root / "stocks/TCS/sources/data.xlsx").write_bytes(b"x")
    with pytest.raises(ToolError, match="Cannot read .xlsx files. Supported: PDF and text files"):
        read_file(ws, settings, "stocks/TCS/sources/data.xlsx")


def test_the_same_tool_reads_a_pdf_by_page(ws, make_pdf, settings):
    ws.create_stock("TCS")
    make_pdf(ws.root / "stocks/TCS/sources/a.pdf", ["first", "second", "third"])
    out = read_file(ws, settings, "stocks/TCS/sources/a.pdf", 2, 3)
    assert "pages 2-3 of 3" in out and "--- page 2 ---" in out and "second" in out and "first" not in out
    assert "pages 1-3 of 3" in read_file(ws, settings, "stocks/TCS/sources/a.pdf")   # defaults: from page 1, up to the default count


def test_the_tool_description_explains_what_start_and_end_mean(settings):
    spec = ReadFile().spec(settings)["toolSpec"]
    props = spec["inputSchema"]["json"]["properties"]
    assert "by LINE" in spec["description"] and "by PAGE" in spec["description"]
    assert "line (text file) or first page (PDF)" in props["start"]["description"]
    assert "line (text file) or last page (PDF)" in props["end"]["description"]
