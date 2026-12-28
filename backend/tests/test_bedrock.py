import json

from app.llm import bedrock
from app.llm.bedrock import BedrockLLM


class FakeClient:
    def __init__(self, events):
        self.events = events

    def converse_stream(self, **kwargs):
        return {"stream": iter(self.events)}


def make(events, monkeypatch, interval=0.0):
    monkeypatch.setattr(bedrock, "PROGRESS_INTERVAL_S", interval)
    llm = BedrockLLM.__new__(BedrockLLM)
    llm.client = FakeClient(events)
    return llm


def tool_events(parts):
    ev = [{"contentBlockStart": {"contentBlockIndex": 0, "start": {"toolUse": {"toolUseId": "t1", "name": "edit_file"}}}}]
    ev += [{"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"toolUse": {"input": p}}}} for p in parts]
    ev += [{"contentBlockStop": {"contentBlockIndex": 0}}, {"messageStop": {"stopReason": "tool_use"}},
           {"metadata": {"usage": {"inputTokens": 5, "outputTokens": 9}}}]
    return ev


def test_long_tool_call_reports_progress_with_path_and_size(monkeypatch):
    body = {"path": "stocks/KEI/research/first-look.md", "edits": [{"old_text": "", "new_text": "x" * 500}]}
    raw = json.dumps(body)
    parts = [raw[i:i + 100] for i in range(0, len(raw), 100)]
    out = list(make(tool_events(parts), monkeypatch).stream("m", [], [], [], 100))
    progress = [e for e in out if e["type"] == "tool_progress"]
    assert progress[0] == {"type": "tool_progress", "id": "t1", "name": "edit_file", "chars": 0, "path": None}
    assert progress[-1]["chars"] == len(raw)
    assert progress[-1]["path"] == "stocks/KEI/research/first-look.md"
    assert [p["chars"] for p in progress] == sorted(p["chars"] for p in progress)
    final = out[-1]
    assert final["type"] == "message" and final["content"][0]["toolUse"]["input"] == body


def test_progress_is_throttled(monkeypatch):
    parts = ['{"path": "a.md", "x": "'] + ["y" * 10] * 200 + ['"}']
    out = list(make(tool_events(parts), monkeypatch, interval=3600).stream("m", [], [], [], 100))
    assert sum(1 for e in out if e["type"] == "tool_progress") == 1   # only the start event
    assert out[-1]["content"][0]["toolUse"]["input"]["path"] == "a.md"
