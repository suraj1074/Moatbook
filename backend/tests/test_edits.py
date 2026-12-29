import pytest

from app.edits import EditError, archive_thesis, edit_file, write_document


@pytest.fixture
def stock(ws):
    ws.create_stock("POLYCAB")
    return ws


def read(ws, rel):
    return (ws.root / rel).read_text()


def E(old, new):
    return {"old_text": old, "new_text": new}


NOTE = "stocks/POLYCAB/research/note.md"


def test_replace_exact_text(stock, settings):
    (stock.root / NOTE).write_text("alpha\nbeta\ngamma\n")
    r = edit_file(stock, settings, NOTE, [E("beta", "BETA!")])
    assert read(stock, NOTE) == "alpha\nBETA!\ngamma\n"
    assert (r.additions, r.deletions) == (1, 1)
    assert "-beta" in r.diff and "+BETA!" in r.diff


def test_text_must_match_exactly_once(stock, settings):
    (stock.root / NOTE).write_text("x\nx\ny\n")
    with pytest.raises(EditError, match="matches 2 places"):
        edit_file(stock, settings, NOTE, [E("x", "z")])
    with pytest.raises(EditError, match="not found"):
        edit_file(stock, settings, NOTE, [E("missing", "z")])
    assert read(stock, NOTE) == "x\nx\ny\n"


def test_failed_second_edit_changes_nothing(stock, settings):
    (stock.root / NOTE).write_text("one\ntwo\n")
    with pytest.raises(EditError):
        edit_file(stock, settings, NOTE, [E("one", "1"), E("nope", "x")])
    assert read(stock, NOTE) == "one\ntwo\n"


def test_append_and_create(stock, settings):
    p = "stocks/POLYCAB/research/new.md"
    r = edit_file(stock, settings, p, [E("", "# Note\nfirst")])
    assert r.created and read(stock, p) == "# Note\nfirst"
    edit_file(stock, settings, p, [E("", "second")])
    assert read(stock, p) == "# Note\nfirst\nsecond"


def test_no_op_and_size_cap(stock, settings):
    (stock.root / NOTE).write_text("a\n")
    with pytest.raises(EditError, match="changes nothing"):
        edit_file(stock, settings, NOTE, [E("a", "a")])
    with pytest.raises(EditError, match="exceed"):
        edit_file(stock, settings, "stocks/POLYCAB/research/big.md", [E("", "x" * 250_000)])


@pytest.mark.parametrize("path", [
    "stocks/POLYCAB/sources/report.pdf",             # not markdown
    "stocks/POLYCAB/sources/notes.md",               # originals are never edited
    "stocks/NOPE/research/a.md",                     # unknown stock
    "stocks/POLYCAB",                                # too shallow
    "README.md",
    "../outside.md",
    "/etc/passwd.md",
    "stocks/POLYCAB/.hidden.md",
    "stocks/POLYCAB/archived_thesis/thesis-v1-2026-01-01.md",
])
def test_paths_the_model_may_not_write(stock, path, settings):
    with pytest.raises(EditError):
        edit_file(stock, settings, path, [E("", "x")])


def test_only_the_raw_screener_file_is_protected(stock, settings):
    with pytest.raises(EditError, match="refresh_financials"):
        edit_file(stock, settings, "stocks/POLYCAB/financials/screener.md", [E("", "sneaky line")])
    with pytest.raises(EditError, match="refresh_financials"):
        write_document(stock, settings, "stocks/POLYCAB/financials/screener.md", "x")
    # the code does not gate thesis.md / tracking.md: waiting for the user's yes is a rule in the prompt
    edit_file(stock, settings, "stocks/POLYCAB/thesis.md", [E("", "an appended line")])
    assert "an appended line" in read(stock, "stocks/POLYCAB/thesis.md")


def test_custom_ratios_can_be_written(stock, settings):
    edit_file(stock, settings, "stocks/POLYCAB/financials/custom-ratios.md", [E("", "| Ratio |\n")])
    assert (stock.root / "stocks/POLYCAB/financials/custom-ratios.md").exists()


def test_write_file_replaces_a_whole_document_and_reports_the_diff(stock, settings):
    r = write_document(stock, settings, "stocks/POLYCAB/thesis.md", "# POLYCAB - Thesis\n\nbrand new text", "Rewrote the thesis")
    assert read(stock, "stocks/POLYCAB/thesis.md") == "# POLYCAB - Thesis\n\nbrand new text\n"
    assert r.deletions > 3 and r.additions >= 1 and "+brand new text" in r.diff and r.summary == "Rewrote the thesis"


def test_write_file_creates_new_notes_and_refuses_pointless_or_dangerous_writes(stock, settings):
    assert write_document(stock, settings, "stocks/POLYCAB/research/new.md", "# note").created is True
    with pytest.raises(EditError, match="empty"):
        write_document(stock, settings, "stocks/POLYCAB/thesis.md", "   ")
    with pytest.raises(EditError, match="exactly this content"):
        write_document(stock, settings, "stocks/POLYCAB/research/new.md", "# note")
    for path in ("stocks/POLYCAB/sources/a.md", "stocks/POLYCAB/archived_thesis/x.md", "stocks/POLYCAB/report.pdf", "../x.md", "stocks/NOPE/thesis.md"):
        with pytest.raises(EditError):
            write_document(stock, settings, path, "x")


def test_archive_thesis_makes_an_exact_copy_in_its_own_folder(stock):
    old = read(stock, "stocks/POLYCAB/thesis.md")
    assert not (stock.root / "stocks/POLYCAB/archived_thesis").exists()
    first = archive_thesis(stock, "polycab", today="2027-03-01")
    second = archive_thesis(stock, "POLYCAB", today="2027-03-01")
    assert first == "stocks/POLYCAB/archived_thesis/thesis-2027-03-01.md" and second.endswith("thesis-2027-03-01-2.md")
    assert read(stock, first) == old
    with pytest.raises(EditError, match="no stock folder"):
        archive_thesis(stock, "NOPE")
    (stock.root / "stocks/POLYCAB/thesis.md").unlink()
    with pytest.raises(EditError, match="no thesis.md"):
        archive_thesis(stock, "POLYCAB")


# ------------------------------------------------------------------ what the model may write
@pytest.mark.parametrize("path", [
    "stocks/POLYCAB/thesis.md",
    "stocks/POLYCAB/tracking.md",
    "stocks/POLYCAB/financials/custom-ratios.md",
    "stocks/POLYCAB/research/anything.md",
    "stocks/POLYCAB/research/deep-dives/margin.md",
])
def test_the_model_may_write_core_documents_and_the_research_folder(stock, settings, path):
    edit_file(stock, settings, path, [E("", "ok")])
    assert "ok" in read(stock, path)


@pytest.mark.parametrize("path", [
    "stocks/POLYCAB/notes.md",                   # loose notes belong in research/
    "stocks/POLYCAB/risks.md",
    "stocks/POLYCAB/financials/other.md",
    "stocks/POLYCAB/financials/ideas/x.md",
])
def test_everything_else_in_a_stock_folder_is_refused_and_points_to_research(stock, settings, path):
    with pytest.raises(EditError, match="research/"):
        edit_file(stock, settings, path, [E("", "x")])
    with pytest.raises(EditError, match="research/"):
        write_document(stock, settings, path, "x")


def test_the_size_limits_come_from_settings(stock, settings):
    settings.edit_max_file_chars = 50
    with pytest.raises(EditError, match="exceed 50"):
        write_document(stock, settings, NOTE, "x" * 51)
    settings.edit_max_file_chars, settings.edit_max_diff_lines = 200_000, 5
    r = write_document(stock, settings, NOTE, "\n".join(f"line {i}" for i in range(40)))
    assert "diff truncated" in r.diff
