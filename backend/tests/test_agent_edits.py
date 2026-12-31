import pytest

from app.agent.loop import run_agent
from app.agent.tools import ToolError, ToolSession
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


def test_tools_surface_errors_as_tool_errors(stock, settings):
    s = ToolSession(stock, settings)
    (stock.root / NOTE).write_text("exists\n")
    with pytest.raises(ToolError, match="not found"):
        s.run("edit_file", {"path": NOTE, "edits": [E("zzz", "y")]})
    with pytest.raises(ToolError, match="Bad arguments"):
        s.run("edit_file", {"nope": 1})


def test_specs_list_the_write_tools_and_no_proposal_machinery(stock, settings):
    names = {t["toolSpec"]["name"] for t in ToolSession(stock, settings).specs()}
    assert {"edit_file", "write_file", "refresh_financials", "download_document", "load_skill"} <= names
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


def test_tools_write_through_the_session(stock, settings):
    s = ToolSession(stock, settings)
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
