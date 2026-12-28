import pytest

from app.agent.loop import run_agent
from app.agent.registry import ToolSession
from app.agent.tools import ToolError
from app.edits import EditError, archive_thesis, edit_file, write_document
from app.schemas import ChatMessage, ChatRequest
from tests.conftest import FakeLLM


@pytest.fixture
def stock(ws):
    ws.create_stock("POLYCAB")
    return ws


def read(ws, rel):
    return (ws.root / rel).read_text()


def E(old, new):
    return {"old_text": old, "new_text": new}


NOTE = "stocks/POLYCAB/research/note.md"


def test_replace_exact_text(stock):
    (stock.root / NOTE).write_text("alpha\nbeta\ngamma\n")
    r = edit_file(stock, NOTE, [E("beta", "BETA!")])
    assert read(stock, NOTE) == "alpha\nBETA!\ngamma\n"
    assert (r.additions, r.deletions) == (1, 1)
    assert "-beta" in r.diff and "+BETA!" in r.diff


def test_text_must_match_exactly_once(stock):
    (stock.root / NOTE).write_text("x\nx\ny\n")
    with pytest.raises(EditError, match="matches 2 places"):
        edit_file(stock, NOTE, [E("x", "z")])
    with pytest.raises(EditError, match="not found"):
        edit_file(stock, NOTE, [E("missing", "z")])
    assert read(stock, NOTE) == "x\nx\ny\n"


def test_failed_second_edit_changes_nothing(stock):
    (stock.root / NOTE).write_text("one\ntwo\n")
    with pytest.raises(EditError):
        edit_file(stock, NOTE, [E("one", "1"), E("nope", "x")])
    assert read(stock, NOTE) == "one\ntwo\n"


def test_append_and_create(stock):
    p = "stocks/POLYCAB/research/new.md"
    r = edit_file(stock, p, [E("", "# Note\nfirst")])
    assert r.created and read(stock, p) == "# Note\nfirst"
    edit_file(stock, p, [E("", "second")])
    assert read(stock, p) == "# Note\nfirst\nsecond"


def test_no_op_and_size_cap(stock):
    (stock.root / NOTE).write_text("a\n")
    with pytest.raises(EditError, match="changes nothing"):
        edit_file(stock, NOTE, [E("a", "a")])
    with pytest.raises(EditError, match="exceed"):
        edit_file(stock, "stocks/POLYCAB/research/big.md", [E("", "x" * 250_000)])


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
def test_paths_the_model_may_not_write(stock, path):
    with pytest.raises(EditError):
        edit_file(stock, path, [E("", "x")])


def test_only_the_raw_screener_file_is_protected(stock):
    with pytest.raises(EditError, match="refresh_financials"):
        edit_file(stock, "stocks/POLYCAB/financials/screener.md", [E("", "sneaky line")])
    with pytest.raises(EditError, match="refresh_financials"):
        write_document(stock, "stocks/POLYCAB/financials/screener.md", "x")
    # the code does not gate thesis.md / tracking.md: waiting for the user's yes is a rule in the prompt
    edit_file(stock, "stocks/POLYCAB/thesis.md", [E("", "an appended line")])
    assert "an appended line" in read(stock, "stocks/POLYCAB/thesis.md")


def test_custom_ratios_can_be_written(stock):
    edit_file(stock, "stocks/POLYCAB/financials/custom-ratios.md", [E("", "| Ratio |\n")])
    assert (stock.root / "stocks/POLYCAB/financials/custom-ratios.md").exists()


def test_tools_surface_errors_as_tool_errors(stock, settings):
    s = ToolSession(stock, settings)
    (stock.root / NOTE).write_text("exists\n")
    with pytest.raises(ToolError, match="not found"):
        s.run("edit_file", {"path": NOTE, "edits": [E("zzz", "y")]})
    with pytest.raises(ToolError, match="Bad arguments"):
        s.run("edit_file", {"nope": 1})


def test_specs_list_the_write_tools_and_no_proposal_machinery(stock, settings):
    names = {t["toolSpec"]["name"] for t in ToolSession(stock, settings).specs()}
    assert {"edit_file", "write_file", "archive_thesis", "refresh_financials", "download_document", "load_instructions"} <= names
    assert not {"propose_core_update", "start_new_thesis_version"} & names


def test_agent_edit_emits_file_edited_event(stock, settings):
    llm = FakeLLM([
        [{"toolUse": {"toolUseId": "1", "name": "edit_file", "input": {
            "path": "stocks/POLYCAB/research/notes.md", "edits": [E("", "# Margin\n12-14% guided")], "summary": "Added margin guidance"}}}],
        [{"text": "Done."}],
    ])
    req = ChatRequest(messages=[ChatMessage(role="user", text="note the margin guidance")], context={"stock": "POLYCAB"})
    events = list(run_agent(stock, llm, settings, req))
    edited = next(e for e in events if e["type"] == "file_edited")
    assert edited["path"] == "stocks/POLYCAB/research/notes.md" and edited["additions"] > 0
    assert "12-14% guided" in edited["diff"]
    assert "12-14% guided" in read(stock, "stocks/POLYCAB/research/notes.md")


# ------------------------------------------------------------------ whole-document writes and the archive copy
def test_write_file_replaces_a_whole_document_and_reports_the_diff(stock):
    r = write_document(stock, "stocks/POLYCAB/thesis.md", "# POLYCAB - Thesis\n\nbrand new text", "Rewrote the thesis")
    assert read(stock, "stocks/POLYCAB/thesis.md") == "# POLYCAB - Thesis\n\nbrand new text\n"
    assert r.deletions > 3 and r.additions >= 1 and "+brand new text" in r.diff and r.summary == "Rewrote the thesis"


def test_write_file_creates_new_notes_and_refuses_pointless_or_dangerous_writes(stock):
    assert write_document(stock, "stocks/POLYCAB/research/new.md", "# note").created is True
    with pytest.raises(EditError, match="empty"):
        write_document(stock, "stocks/POLYCAB/thesis.md", "   ")
    with pytest.raises(EditError, match="exactly this content"):
        write_document(stock, "stocks/POLYCAB/research/new.md", "# note")
    for path in ("stocks/POLYCAB/sources/a.md", "stocks/POLYCAB/archived_thesis/x.md", "stocks/POLYCAB/report.pdf", "../x.md", "stocks/NOPE/thesis.md"):
        with pytest.raises(EditError):
            write_document(stock, path, "x")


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


def test_tools_write_and_archive_through_the_session(stock, settings):
    s = ToolSession(stock, settings)
    assert "Copied the current thesis" in s.run("archive_thesis", {"stock": "POLYCAB"})
    assert s.changed and "archived_thesis" in s.changed[0]
    out = s.run("write_file", {"path": "stocks/POLYCAB/tracking.md", "content": "# POLYCAB - Tracking\n\nnew", "summary": "x", "unknown_arg": 1})
    assert "Replaced stocks/POLYCAB/tracking.md" in out and s.edits[-1].path == "stocks/POLYCAB/tracking.md"
    with pytest.raises(ToolError, match="empty"):
        s.run("write_file", {"path": "stocks/POLYCAB/tracking.md", "content": ""})


def test_agent_writes_a_whole_document_and_the_user_sees_the_diff_event(stock, settings):
    llm = FakeLLM([
        [{"toolUse": {"toolUseId": "1", "name": "write_file", "input": {
            "path": "stocks/POLYCAB/thesis.md", "content": "# POLYCAB - Thesis\n\nWhole new thesis.", "summary": "Reassessed"}}}],
        [{"text": "Applied."}],
    ])
    req = ChatRequest(messages=[ChatMessage(role="user", text="yes, apply")], context={"stock": "POLYCAB"})
    events = list(run_agent(stock, llm, settings, req))
    edited = next(e for e in events if e["type"] == "file_edited")
    assert edited["path"] == "stocks/POLYCAB/thesis.md" and "+Whole new thesis." in edited["diff"]
