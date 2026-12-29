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


def test_reasoning_streams_as_thinking_and_is_kept_with_its_signature(monkeypatch):
    events = [
        {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"reasoningContent": {"text": "First, "}}}},
        {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"reasoningContent": {"text": "the margins."}}}},
        {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"reasoningContent": {"signature": "abc"}}}},
        {"contentBlockDelta": {"contentBlockIndex": 1, "delta": {"text": "Answer"}}},
        {"messageStop": {"stopReason": "end_turn"}},
    ]
    out = list(make(events, monkeypatch).stream("m", [], [], [], 100))
    assert [e["text"] for e in out if e["type"] == "thinking_delta"] == ["First, ", "the margins."]
    assert out[-1]["content"] == [
        {"reasoningContent": {"reasoningText": {"text": "First, the margins.", "signature": "abc"}}},
        {"text": "Answer"},
    ]
def test_reasoning_without_a_signature_is_not_kept(monkeypatch):
    events = [{"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"reasoningContent": {"text": "x"}}}},
              {"messageStop": {"stopReason": "end_turn"}}]
    assert list(make(events, monkeypatch).stream("m", [], [], [], 100))[-1]["content"] == []
def test_summarized_thinking_is_requested_unless_switched_off(monkeypatch):
    class Capture(FakeClient):
        def converse_stream(self, **kwargs):
            self.kwargs = kwargs
            return super().converse_stream(**kwargs)
    llm = make([{"messageStop": {"stopReason": "end_turn"}}], monkeypatch)
    llm.client = Capture([{"messageStop": {"stopReason": "end_turn"}}])
    list(llm.stream("m", [], [], [], 100))
    assert llm.client.kwargs["additionalModelRequestFields"] == {"thinking": {"type": "adaptive", "display": "summarized"}}
    llm.show_thinking = False
    list(llm.stream("m", [], [], [], 100))
    assert "additionalModelRequestFields" not in llm.client.kwargs
# --- credential pre-check and profile selection ---
import pytest
from botocore.exceptions import ClientError, NoCredentialsError, ProfileNotFound
from app.llm.base import LLMError
from app.llm.bedrock import check_credentials


class FakeSession:
    def __init__(self, creds=object(), sts_error=None):
        self.creds, self.sts_error = creds, sts_error

    def get_credentials(self):
        return self.creds

    def client(self, name, **kwargs):
        err = self.sts_error

        class Sts:
            def get_caller_identity(self):
                if err:
                    raise err
                return {"Account": "1"}
        return Sts()


def test_check_credentials_ok():
    check_credentials(FakeSession(), "us-west-2", "dev")


def test_check_credentials_missing_names_profile():
    with pytest.raises(LLMError, match="No AWS credentials found.*profile 'dev'.*aws sso login --profile dev"):
        check_credentials(FakeSession(creds=None), "us-west-2", "dev")


def test_check_credentials_expired():
    err = ClientError({"Error": {"Code": "ExpiredToken", "Message": "x"}}, "GetCallerIdentity")
    with pytest.raises(LLMError, match="expired or invalid.*profile 'dev'"):
        check_credentials(FakeSession(sts_error=err), "us-west-2", "dev")


def test_check_credentials_without_profile_suggests_setting():
    with pytest.raises(LLMError, match="MOATBOOK_AWS_PROFILE"):
        check_credentials(FakeSession(creds=None), "us-west-2")


def test_unknown_profile_is_reported(monkeypatch):
    def boom(profile_name=None):
        raise ProfileNotFound(profile=profile_name)
    monkeypatch.setattr(bedrock.boto3, "Session", boom)
    with pytest.raises(LLMError, match="profile 'nope' was not found"):
        BedrockLLM("us-west-2", "nope")


def test_init_uses_profile_and_checks_before_client(monkeypatch):
    seen = {}

    class S(FakeSession):
        region_name = "us-east-1"
        def __init__(self, profile_name=None):
            super().__init__(creds=None)
            seen["profile"] = profile_name
    monkeypatch.setattr(bedrock.boto3, "Session", S)
    with pytest.raises(LLMError):
        BedrockLLM(None, "work")
    assert seen["profile"] == "work"
