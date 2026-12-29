import pytest

from app.agent.context import build_messages, normalize_history
from app.agent.loop import run_agent
from app.agent.tools import ToolError, list_files, read_file, read_pdf_pages, run_tool, search_in_file
from app.schemas import ChatMessage, ChatRequest, Chip
from tests.conftest import FakeLLM


def msg(role, text, chips=None):
    return ChatMessage(role=role, text=text, chips=chips or [])


# ------------------------------------------------------------------ history
def test_normalize_drops_leading_assistant_and_empty_and_merges():
    out = normalize_history([
        msg("assistant", "stale"),
        msg("user", "q1"),
        msg("assistant", ""),          # failed reply
        msg("user", "q2"),
    ])
    assert [(m.role, m.text) for m in out] == [("user", "q1\n\nq2")]


def test_build_messages_includes_context_chips_and_thesis(ws):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/thesis.md").write_text("# TCS thesis\nMargins are the story.")
    req = ChatRequest(
        messages=[msg("user", "Does this hurt?", [Chip(file="stocks/TCS/thesis.md", text="margin fell", start_line=3, end_line=4)])],
        context={"stock": "TCS", "open_file": "stocks/TCS/tracking.md"},
    )
    text = build_messages(ws, req)[0]["content"][0]["text"]
    assert "Active stock: TCS" in text
    assert "Margins are the story." in text                       # thesis auto-included
    assert '<quote file="stocks/TCS/thesis.md" lines="3-4">' in text
    assert "currently open in the viewer" in text                 # risks.md is the open file
    assert text.rstrip().endswith("Does this hurt?")


def test_build_messages_ignores_traversal_in_stock_and_open_file(ws):
    ws.create_stock("TCS")
    req = ChatRequest(messages=[msg("user", "hi")], context={"stock": "..", "open_file": "../../etc/passwd"})
    text = build_messages(ws, req)[0]["content"][0]["text"]
    assert "Active stock: none selected" in text
    assert "passwd" not in text


def test_build_messages_requires_last_user_message(ws):
    with pytest.raises(ValueError):
        build_messages(ws, ChatRequest(messages=[msg("user", "a"), msg("assistant", "b")]))


# ------------------------------------------------------------------ loop
def test_loop_runs_tool_and_feeds_result_back(ws, settings):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/research/n.md").write_text("alpha\nbeta\n")
    llm = FakeLLM([
        [{"text": "Let me look."}, {"toolUse": {"toolUseId": "t1", "name": "read_file", "input": {"path": "stocks/TCS/research/n.md"}}}],
        [{"text": "It says beta [stocks/TCS/research/n.md L2]."}],
    ])
    events = list(run_agent(ws, llm, settings, ChatRequest(messages=[msg("user", "what is in n.md?")], context={"stock": "TCS"})))
    kinds = [e["type"] for e in events]
    # a paragraph break is inserted between text written before and after the tool call
    assert kinds == ["text_delta", "tool_start", "tool_end", "text_delta", "text_delta", "usage"]
    assert events[3]["text"] == "\n\n"
    assert events[2]["ok"] is True
    assert events[-1]["input"] == 20 and events[-1]["cache_read"] == 6

    second_call_messages = llm.calls[1]["messages"]
    assert second_call_messages[-2]["role"] == "assistant"
    result = second_call_messages[-1]["content"][0]["toolResult"]
    assert result["toolUseId"] == "t1" and result["status"] == "success"
    assert "2: beta" in result["content"][0]["text"]


def test_loop_streams_thinking_and_hands_it_back_with_tool_results(ws, settings):
    ws.create_stock("TCS")
    think1 = {"reasoningContent": {"reasoningText": {"text": "Check the file first.", "signature": "sig1"}}}
    think2 = {"reasoningContent": {"reasoningText": {"text": "Beta it is.", "signature": "sig2"}}}
    llm = FakeLLM([
        [think1, {"toolUse": {"toolUseId": "t1", "name": "list_files", "input": {}}}],
        [think2, {"text": "Done."}],
    ])
    events = list(run_agent(ws, llm, settings, ChatRequest(messages=[msg("user", "x")], context={"stock": "TCS"})))
    thinking = [e["text"] for e in events if e["type"] == "thinking_delta"]
    assert thinking == ["Check the file first.", "\n\n", "Beta it is."]   # later reasoning starts a new paragraph
    assistant = llm.calls[1]["messages"][-2]
    assert assistant["role"] == "assistant" and assistant["content"][0] == think1   # signature kept for the model
def test_loop_ignores_a_reply_that_was_cut_off_while_thinking(ws, settings):
    class CutOff(FakeLLM):
        def stream(self, *a, **k):
            self.calls.append({})
            yield {"type": "message", "content": [{"reasoningContent": {"reasoningText": {"text": "hmm", "signature": "s"}}}],
                   "stop_reason": "max_tokens", "usage": {}}
    llm = CutOff([])
    events = list(run_agent(ws, llm, settings, ChatRequest(messages=[msg("user", "x")])))
    assert len(llm.calls) == 1   # no automatic "continue" on a reply that holds no text
    assert any(e["type"] == "error" and "cut off" in e["message"] for e in events)
def test_loop_reports_tool_errors_to_model_and_continues(ws, settings):
    llm = FakeLLM([
        [{"toolUse": {"toolUseId": "t1", "name": "read_file", "input": {"path": "../../etc/passwd"}}}],
        [{"text": "Could not read it."}],
    ])
    events = list(run_agent(ws, llm, settings, ChatRequest(messages=[msg("user", "x")])))
    end = next(e for e in events if e["type"] == "tool_end")
    assert end["ok"] is False
    assert llm.calls[1]["messages"][-1]["content"][0]["toolResult"]["status"] == "error"


def test_loop_caps_steps(ws, settings):
    settings.max_agent_steps = 3
    looping = [[{"toolUse": {"toolUseId": f"t{i}", "name": "list_files", "input": {}}}] for i in range(3)]
    events = list(run_agent(ws, FakeLLM(looping), settings, ChatRequest(messages=[msg("user", "x")])))
    assert events[-2]["type"] == "error" and "3 tool steps" in events[-2]["message"]


def test_loop_marks_system_and_tools_for_caching(ws, settings):
    llm = FakeLLM([[{"text": "ok"}]])
    list(run_agent(ws, llm, settings, ChatRequest(messages=[msg("user", "x")])))
    assert llm.calls[0]["system"][-1] == {"cachePoint": {"type": "default"}}
    assert llm.calls[0]["tools"][-1] == {"cachePoint": {"type": "default"}}


# ------------------------------------------------------------------ tools
def test_list_files_and_sandbox(ws):
    ws.create_stock("TCS")
    out = list_files(ws, "stocks/TCS")
    assert "stocks/TCS/thesis.md" in out and "stocks/TCS/sources/" in out
    with pytest.raises(ToolError):
        list_files(ws, "../")


def test_read_file_ranges_and_pdf_guard(ws, make_pdf):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/research/n.md").write_text("a\nb\nc\nd")
    assert "2: b\n3: c" in read_file(ws, "stocks/TCS/research/n.md", 2, 3)
    make_pdf(ws.root / "stocks/TCS/sources/a.pdf", ["x"])
    with pytest.raises(ToolError, match="PDF"):
        read_file(ws, "stocks/TCS/sources/a.pdf")


def test_read_pdf_pages_and_search(ws, make_pdf):
    ws.create_stock("TCS")
    pdf = ws.root / "stocks/TCS/sources/a.pdf"
    make_pdf(pdf, ["intro page", "Net interest margin was 3.4 percent", "closing page"])
    out = read_pdf_pages(ws, "stocks/TCS/sources/a.pdf", 2, 3)
    assert "pages 2-3 of 3" in out and "--- page 2 ---" in out and "3.4 percent" in out
    hits = search_in_file(ws, "stocks/TCS/sources/a.pdf", "net interest margin")
    assert hits.splitlines()[1].startswith("p.2")
    assert "No match" in search_in_file(ws, "stocks/TCS/sources/a.pdf", "nonexistent phrase")
    with pytest.raises(ToolError, match="only 3 pages"):
        read_pdf_pages(ws, "stocks/TCS/sources/a.pdf", 9)


def test_search_text_file(ws):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/thesis.md").write_text("one\nGNPA improved\nthree")
    assert "L2: GNPA improved" in search_in_file(ws, "stocks/TCS/thesis.md", "gnpa")


def test_corrupt_pdf_is_a_tool_error(ws):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/sources/bad.pdf").write_bytes(b"not a pdf")
    with pytest.raises(ToolError):
        read_pdf_pages(ws, "stocks/TCS/sources/bad.pdf")


def test_unknown_tool_and_bad_args(ws):
    with pytest.raises(ToolError):
        run_tool(ws, "rm_rf", {})
    with pytest.raises(ToolError):
        run_tool(ws, "read_file", {"nope": 1})


# ------------------------------------------------------------------ long-run behaviour
def test_last_message_carries_a_cache_point_but_history_does_not(ws, settings):
    llm = FakeLLM([
        [{"toolUse": {"toolUseId": "1", "name": "list_files", "input": {}}}],
        [{"text": "done"}],
    ])
    list(run_agent(ws, llm, settings, ChatRequest(messages=[msg("user", "x")])))
    for call in llm.calls:
        assert call["messages"][-1]["content"][-1] == {"cachePoint": {"type": "default"}}
        assert sum(1 for m in call["messages"][:-1] for b in m["content"] if "cachePoint" in b) == 0


def test_old_tool_output_is_trimmed_when_over_budget():
    from app.agent.loop import KEEP_RECENT_MESSAGES, shrink_history

    big = "x" * 60_000

    def tool_msg(i):
        return {"role": "user", "content": [{"toolResult": {"toolUseId": str(i), "status": "success", "content": [{"text": big}]}}]}

    messages = [{"role": "user", "content": [{"text": "q"}]}]
    for i in range(8):
        messages += [{"role": "assistant", "content": [{"toolUse": {"toolUseId": str(i), "name": "t", "input": {}}}]}, tool_msg(i)]
    shrink_history(messages, budget=200_000)
    texts = [b["toolResult"]["content"][0]["text"] for m in messages for b in m["content"] if "toolResult" in b]
    assert "trimmed" in texts[0]                         # oldest trimmed
    assert texts[-1] == big                              # recent results intact
    assert sum(len(t) for t in texts) <= 200_000 + 5_000
    assert KEEP_RECENT_MESSAGES >= 2


def test_cut_off_tool_call_is_reported_back_and_loop_continues(ws, settings):
    class CutOffLLM(FakeLLM):
        def stream(self, model_id, system, messages, tools, max_tokens):
            self.calls.append({"messages": list(messages)})
            if len(self.calls) == 1:
                yield {"type": "message", "stop_reason": "max_tokens", "usage": {},
                       "content": [{"toolUse": {"toolUseId": "1", "name": "edit_file", "input": {}}}]}
            else:
                yield {"type": "text_delta", "text": "ok"}
                yield {"type": "message", "stop_reason": "end_turn", "usage": {}, "content": [{"text": "ok"}]}

    llm = CutOffLLM([])
    events = list(run_agent(ws, llm, settings, ChatRequest(messages=[msg("user", "x")])))
    end = next(e for e in events if e["type"] == "tool_end")
    assert end["ok"] is False and "cut off" in end["summary"]
    assert events[-1]["type"] == "usage"
    assert len(llm.calls) == 2


def test_tool_progress_events_pass_through_the_loop(ws, settings):
    class ProgressLLM(FakeLLM):
        def stream(self, model_id, system, messages, tools, max_tokens):
            yield {"type": "tool_progress", "id": "t", "name": "edit_file", "chars": 10, "path": "stocks/X/a.md"}
            yield {"type": "text_delta", "text": "hi"}
            yield {"type": "message", "stop_reason": "end_turn", "usage": {}, "content": [{"text": "hi"}]}

    events = list(run_agent(ws, ProgressLLM([]), settings, ChatRequest(messages=[msg("user", "x")])))
    assert [e["type"] for e in events] == ["tool_progress", "text_delta", "usage"]


# ------------------------------------------------------------------ output limit, history budget, commands in history
def test_a_reply_cut_off_by_the_output_limit_is_continued_automatically(ws, settings):
    class CutThenFinish(FakeLLM):
        def stream(self, model_id, system, messages, tools, max_tokens):
            self.calls.append({"messages": list(messages)})
            n = len(self.calls)
            text, stop = {1: ("The first half of a long", "max_tokens"), 2: (" answer, and the rest.", "end_turn")}[n]
            yield {"type": "text_delta", "text": text}
            yield {"type": "message", "stop_reason": stop, "usage": {}, "content": [{"text": text}]}

    llm = CutThenFinish([])
    events = list(run_agent(ws, llm, settings, ChatRequest(messages=[msg("user", "write a lot")])))
    assert "".join(e["text"] for e in events if e["type"] == "text_delta") == "The first half of a long answer, and the rest."
    assert not any(e["type"] == "error" for e in events)
    resumed = llm.calls[1]["messages"]
    assert resumed[-2]["role"] == "assistant" and resumed[-1]["role"] == "user"
    assert "Continue exactly where you stopped" in resumed[-1]["content"][0]["text"]


def test_continuation_stops_after_two_tries_and_says_how_to_go_on(ws, settings):
    class AlwaysCut(FakeLLM):
        def stream(self, model_id, system, messages, tools, max_tokens):
            self.calls.append({"messages": list(messages)})
            yield {"type": "text_delta", "text": "more "}
            yield {"type": "message", "stop_reason": "max_tokens", "usage": {}, "content": [{"text": "more "}]}

    llm = AlwaysCut([])
    events = list(run_agent(ws, llm, settings, ChatRequest(messages=[msg("user", "x")])))
    assert len(llm.calls) == 3                                     # the reply plus two continuations
    err = next(e for e in events if e["type"] == "error")
    assert "Press Continue" in err["message"]


def test_only_the_newest_message_expands_a_slash_command(ws):
    ws.create_stock("TCS")
    req = ChatRequest(
        messages=[msg("user", "/first-look"), msg("assistant", "Done. The screening view is Yes."), msg("user", "/reassess")],
        context={"stock": "TCS"},
    )
    out = build_messages(ws, req)
    assert out[0]["content"][0]["text"] == "/first-look"          # kept as typed
    assert "Reassess the active stock" in out[-1]["content"][0]["text"]


def test_history_is_capped_by_size_and_still_starts_with_the_user(ws):
    from app.agent.context import fit_budget

    big = "x" * 70_000
    history = [msg("user", "one"), msg("assistant", big), msg("user", "two"), msg("assistant", big), msg("user", "three")]
    kept = fit_budget(history, budget=120_000)
    assert kept[0].role == "user" and kept[-1].text == "three"
    assert sum(len(m.text) for m in kept) <= 120_000 + 10
    assert [m.text for m in kept][-1] == "three" and len(kept) < len(history)
    assert fit_budget([msg("user", "y" * 150_000)], budget=100)[0].text.startswith("y")   # the newest always stays
def test_each_quote_carries_its_own_question(ws):
    ws.create_stock("TCS")
    chips = [
        Chip(file="stocks/TCS/sources/a.pdf", text="margin fell", page=4, question="Why did margin fall?"),
        Chip(file="stocks/TCS/sources/a.pdf", text="capex up", page=9, question="  Is capex one-off?  "),
        Chip(file="stocks/TCS/sources/a.pdf", text="plain quote", page=11),
    ]
    req = ChatRequest(messages=[msg("user", "Answer each question.", chips)], context={"stock": "TCS"})
    text = build_messages(ws, req)[0]["content"][0]["text"]
    assert '<quote file="stocks/TCS/sources/a.pdf" page="4">\nmargin fell\n</quote>\n<question>Why did margin fall?</question>' in text
    assert "<question>Is capex one-off?</question>" in text
    assert text.count("<question>") == 2                          # the third quote has no question
    assert text.index("margin fell") < text.index("capex up") < text.index("plain quote")
