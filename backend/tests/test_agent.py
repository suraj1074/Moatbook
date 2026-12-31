import pytest


from app.agent.context import build_messages, normalize_history


from app.agent.loop import run_agent




from app.schemas import ChatMessage, ChatRequest, Chip


from tests.conftest import FakeLLM


def msg(role, text, chips=None):
    return ChatMessage(role=role, text=text, chips=chips or [])


def test_normalize_drops_leading_assistant_and_empty_and_merges():
    out = normalize_history([
        msg("assistant", "stale"),
        msg("user", "q1"),
        msg("assistant", ""),          # failed reply
        msg("user", "q2"),
    ])
    assert [(m.role, m.text) for m in out] == [("user", "q1\n\nq2")]


def test_build_messages_includes_context_chips_and_thesis(ws, settings):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/thesis.md").write_text("# TCS thesis\nMargins are the story.")
    req = ChatRequest(
        messages=[msg("user", "Does this hurt?", [Chip(file="stocks/TCS/thesis.md", text="margin fell", start_line=3, end_line=4)])],
        context={"stock": "TCS", "open_file": "stocks/TCS/tracking.md"},
    )
    text = build_messages(ws, settings, req)[0]["content"][0]["text"]
    assert "Active stock: TCS" in text
    assert "Margins are the story." in text                       # thesis auto-included
    assert '<quote file="stocks/TCS/thesis.md" lines="3-4">' in text
    assert "currently open in the viewer" in text                 # risks.md is the open file
    assert text.rstrip().endswith("Does this hurt?")


def test_build_messages_ignores_traversal_in_stock_and_open_file(ws, settings):
    ws.create_stock("TCS")
    req = ChatRequest(messages=[msg("user", "hi")], context={"stock": "..", "open_file": "../../etc/passwd"})
    text = build_messages(ws, settings, req)[0]["content"][0]["text"]
    assert "Active stock: none selected" in text
    assert "passwd" not in text


def test_build_messages_requires_last_user_message(ws, settings):
    with pytest.raises(ValueError):
        build_messages(ws, settings, ChatRequest(messages=[msg("user", "a"), msg("assistant", "b")]))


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


def test_loop_tells_the_model_when_a_tool_call_had_broken_json(ws, settings):
    class BrokenJson(FakeLLM):
        def stream(self, model_id, system, messages, tools, max_tokens):
            self.calls.append({"messages": list(messages)})
            if len(self.calls) == 1:
                yield {"type": "message", "stop_reason": "tool_use", "usage": {},
                       "content": [{"toolUse": {"toolUseId": "t1", "name": "list_files", "input": {}}}],
                       "invalid_tool_calls": {"t1": "the arguments were not valid JSON (Unterminated string)"}}
            else:
                yield {"type": "message", "stop_reason": "end_turn", "usage": {}, "content": [{"text": "ok"}]}
    llm = BrokenJson([])
    events = list(run_agent(ws, llm, settings, ChatRequest(messages=[msg("user", "x")])))
    end = next(e for e in events if e["type"] == "tool_end")
    assert end["ok"] is False and "not valid JSON" in end["summary"]       # the tool did not run with empty arguments
    result = llm.calls[1]["messages"][-1]["content"][0]["toolResult"]
    assert result["status"] == "error" and "valid JSON arguments" in result["content"][0]["text"]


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


def test_last_message_carries_a_cache_point_but_history_does_not(ws, settings):
    llm = FakeLLM([
        [{"toolUse": {"toolUseId": "1", "name": "list_files", "input": {}}}],
        [{"text": "done"}],
    ])
    list(run_agent(ws, llm, settings, ChatRequest(messages=[msg("user", "x")])))
    for call in llm.calls:
        assert call["messages"][-1]["content"][-1] == {"cachePoint": {"type": "default"}}
        assert sum(1 for m in call["messages"][:-1] for b in m["content"] if "cachePoint" in b) == 0


def test_old_tool_output_is_trimmed_when_over_budget(settings):
    from app.agent.loop import shrink_history
    settings.agent_history_budget_chars = 200_000

    big = "x" * 60_000

    def tool_msg(i):
        return {"role": "user", "content": [{"toolResult": {"toolUseId": str(i), "status": "success", "content": [{"text": big}]}}]}

    messages = [{"role": "user", "content": [{"text": "q"}]}]
    for i in range(8):
        messages += [{"role": "assistant", "content": [{"toolUse": {"toolUseId": str(i), "name": "t", "input": {}}}]}, tool_msg(i)]
    shrink_history(messages, settings)
    texts = [b["toolResult"]["content"][0]["text"] for m in messages for b in m["content"] if "toolResult" in b]
    assert "trimmed" in texts[0]                         # oldest trimmed
    assert texts[-1] == big                              # recent results intact
    assert sum(len(t) for t in texts) <= 200_000 + 5_000
    assert settings.agent_keep_recent_messages >= 2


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


def test_only_the_newest_message_expands_a_slash_command(ws, settings):
    ws.create_stock("TCS")
    req = ChatRequest(
        messages=[msg("user", "/first-look"), msg("assistant", "Done. The screening view is Yes."), msg("user", "/reassess")],
        context={"stock": "TCS"},
    )
    out = build_messages(ws, settings, req)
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


def test_each_quote_carries_its_own_question(ws, settings):
    ws.create_stock("TCS")
    chips = [
        Chip(file="stocks/TCS/sources/a.pdf", text="margin fell", page=4, question="Why did margin fall?"),
        Chip(file="stocks/TCS/sources/a.pdf", text="capex up", page=9, question="  Is capex one-off?  "),
        Chip(file="stocks/TCS/sources/a.pdf", text="plain quote", page=11),
    ]
    req = ChatRequest(messages=[msg("user", "Answer each question.", chips)], context={"stock": "TCS"})
    text = build_messages(ws, settings, req)[0]["content"][0]["text"]
    assert '<quote file="stocks/TCS/sources/a.pdf" page="4">\nmargin fell\n</quote>\n<question>Why did margin fall?</question>' in text
    assert "<question>Is capex one-off?</question>" in text
    assert text.count("<question>") == 2                          # the third quote has no question
    assert text.index("margin fell") < text.index("capex up") < text.index("plain quote")


# ------------------------------------------------------------------ limits come from Settings
def test_context_limits_follow_settings(ws, settings):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/thesis.md").write_text("T" * 500)
    for i in range(5):
        (ws.root / f"stocks/TCS/research/n{i}.md").write_text("x")
    settings.context_max_file_chars, settings.context_max_listed_files = 100, 3
    text = build_messages(ws, settings, ChatRequest(messages=[msg("user", "hi")], context={"stock": "TCS"}))[0]["content"][0]["text"]
    assert "T" * 100 in text and "T" * 101 not in text and "[truncated]" in text
    assert "more (use list_files)" in text


def test_chat_request_limits_follow_settings(settings):
    from app.schemas import check_chat_request
    settings.chat_max_messages, settings.chat_max_message_chars, settings.chat_max_chips = 2, 10, 1
    settings.chat_max_chip_chars, settings.chat_max_question_chars = 5, 4
    ok = ChatRequest(messages=[msg("user", "hi")])
    check_chat_request(ok, settings)
    bad = {
        "messages": ChatRequest(messages=[msg("user", "a"), msg("assistant", "b"), msg("user", "c")]),
        "message text": ChatRequest(messages=[msg("user", "x" * 11)]),
        "passages": ChatRequest(messages=[msg("user", "q", [Chip(file="f", text="a"), Chip(file="f", text="b")])]),
        "passage text": ChatRequest(messages=[msg("user", "q", [Chip(file="f", text="123456")])]),
        "question": ChatRequest(messages=[msg("user", "q", [Chip(file="f", text="a", question="12345")])]),
    }
    for name, req in bad.items():
        with pytest.raises(ValueError):
            check_chat_request(req, settings)


def test_the_history_trim_keeps_the_number_of_recent_messages_from_settings(settings):
    from app.agent.loop import shrink_history
    settings.agent_history_budget_chars, settings.agent_keep_recent_messages, settings.agent_stub_chars = 1_000, 2, 50
    def result(i):
        return {"role": "user", "content": [{"toolResult": {"toolUseId": str(i), "status": "success", "content": [{"text": "y" * 2_000}]}}]}
    messages = [result(i) for i in range(4)]
    shrink_history(messages, settings)
    texts = [m["content"][0]["toolResult"]["content"][0]["text"] for m in messages]
    assert all("trimmed" in t for t in texts[:2]) and texts[2] == texts[3] == "y" * 2_000


def test_today_is_in_the_configured_time_zone_not_the_servers(ws, settings, monkeypatch):
    import datetime as dt
    from app.agent import context
    monkeypatch.setattr(context, "_now", lambda zone: dt.datetime(2026, 12, 26, 20, 0, tzinfo=dt.timezone.utc).astimezone(zone))
    assert context.today(settings).isoformat() == "2026-12-27"          # 01:30 in India already
    settings.timezone = "UTC"
    assert context.today(settings).isoformat() == "2026-12-26"
    assert "Today: 2026-12-26" in context.build_context_block(ws, settings, None, None)


def test_an_unknown_time_zone_is_refused_at_startup():
    from app.config import Settings
    with pytest.raises(ValueError, match="Unknown time zone"):
        Settings(timezone="Mars/Olympus")
    assert Settings().timezone == "Asia/Kolkata"
