import io
import json

from app.agent.loop import run_agent
from app.downloader import Fetched
from app.schemas import ChatMessage, ChatRequest
from tests.conftest import DL, DOC_URL, FakeLLM, FakeMcp, pdf_file


def test_agent_downloads_then_reads_and_reports_new_files(ws, settings, session_factory, make_pdf, tmp_path):
    mcp = FakeMcp({"get_document_list": json.dumps({"status": "ok", "data": {"earnings_calls": [{"url": DOC_URL}]}})})
    pdf_bytes = pdf_file(make_pdf, tmp_path)
    target = "stocks/POLYCAB/sources/concalls/POLYCAB-concall-Oct-2026.pdf"
    llm = FakeLLM([
        [{"toolUse": {"toolUseId": "1", "name": "get_document_list", "input": {"symbol": "POLYCAB"}}}],
        [{"toolUse": {"toolUseId": "2", "name": "download_document", "input": DL}}],
        [{"toolUse": {"toolUseId": "3", "name": "search_in_file", "input": {"path": target, "query": "revenue growth"}}}],
        [{"text": f"Guidance is 15 to 18 percent [{target} p.1]."}],
    ])
    req = ChatRequest(
        messages=[ChatMessage(role="user", text="What is the growth guidance?")],
        context={"stock": "POLYCAB"},
    )
    events = list(run_agent(ws, llm, settings, req, mcp, fetch=lambda u, m, html: Fetched(io.BytesIO(pdf_bytes), "pdf", u)))
    kinds = [e["type"] for e in events]
    assert kinds.count("tool_end") == 3 and all(e["ok"] for e in events if e["type"] == "tool_end")
    changed = next(e for e in events if e["type"] == "files_changed")
    assert changed["paths"] == [target]
    # the tool list the model saw includes the data tools and the downloader
    names = {t["toolSpec"]["name"] for t in llm.calls[0]["tools"] if "toolSpec" in t}
    assert {"download_document", "get_document_list", "read_file"} <= names
    # tool schemas are identical across steps (keeps the prompt cache valid)
    assert llm.calls[0]["tools"] == llm.calls[3]["tools"]
