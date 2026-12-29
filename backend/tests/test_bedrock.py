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
    llm.profile, llm.region, llm.show_thinking, llm.thinking_effort = None, "us-west-2", True, None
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
from app.config import Settings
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
        BedrockLLM(Settings(aws_region="us-west-2", aws_profile="nope", _env_file=None))


def test_init_uses_profile_and_checks_before_client(monkeypatch):
    seen = {}

    class S(FakeSession):
        region_name = "us-east-1"
        def __init__(self, profile_name=None):
            super().__init__(creds=None)
            seen["profile"] = profile_name
    monkeypatch.setattr(bedrock.boto3, "Session", S)
    with pytest.raises(LLMError):
        BedrockLLM(Settings(aws_profile="work", aws_check_ttl_s=0, _env_file=None))
    assert seen["profile"] == "work"



# --- smaller pieces and settings-driven behaviour

@pytest.fixture(autouse=True)
def _forget_earlier_credential_checks():
    bedrock._CHECKED_AT.clear()


def test_a_tool_call_with_broken_json_is_reported_not_hidden(monkeypatch):
    events = [
        {"contentBlockStart": {"contentBlockIndex": 0, "start": {"toolUse": {"toolUseId": "t1", "name": "read_file"}}}},
        {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"toolUse": {"input": '{"path": "a.md'}}}},
        {"messageStop": {"stopReason": "tool_use"}},
    ]
    final = list(make(events, monkeypatch).stream("m", [], [], [], 100))[-1]
    assert final["content"][0]["toolUse"]["input"] == {}
    assert "not valid JSON" in final["invalid_tool_calls"]["t1"]


def test_a_good_tool_call_is_not_flagged(monkeypatch):
    final = list(make(tool_events(['{"path": "a.md"}']), monkeypatch).stream("m", [], [], [], 100))[-1]
    assert "invalid_tool_calls" not in final


def test_an_error_mid_stream_names_the_profile(monkeypatch):
    class Expired(FakeClient):
        def converse_stream(self, **kwargs):
            raise ClientError({"Error": {"Code": "ExpiredTokenException", "Message": "x"}}, "ConverseStream")
    llm = make([], monkeypatch)
    llm.client, llm.profile = Expired([]), "work"
    with pytest.raises(LLMError, match="profile 'work'"):
        list(llm.stream("m", [], [], [], 100))


@pytest.mark.parametrize("code, text", [
    ("ModelTimeoutException", "took too long"),
    ("ServiceUnavailableException", "temporarily unavailable"),
    ("ModelStreamErrorException", "interrupted"),
    ("ResourceNotFoundException", "could not find that model"),
])
def test_more_aws_errors_get_plain_messages(code, text):
    err = ClientError({"Error": {"Code": code, "Message": "detail"}}, "ConverseStream")
    assert text in str(bedrock._friendly(err))


def test_thinking_effort_is_sent_when_set(monkeypatch):
    llm = make([{"messageStop": {"stopReason": "end_turn"}}], monkeypatch)
    llm.thinking_effort = "high"
    request = llm._request("m", [], [], [], 100)
    assert request["additionalModelRequestFields"] == {"thinking": bedrock.THINKING, "output_config": {"effort": "high"}}


class RecordingSession(FakeSession):
    region_name = None
    checks = 0
    clients = []

    def __init__(self, profile_name=None):
        super().__init__()

    def client(self, name, **kwargs):
        RecordingSession.clients.append((name, kwargs))
        if name == "sts":
            RecordingSession.checks += 1
        return super().client(name, **kwargs)


def test_settings_drive_region_timeouts_and_retries(monkeypatch):
    RecordingSession.clients, RecordingSession.checks = [], 0
    monkeypatch.setattr(bedrock.boto3, "Session", RecordingSession)
    BedrockLLM(Settings(aws_default_region="ap-south-1", aws_read_timeout_s=42, aws_max_attempts=5, _env_file=None))
    name, kwargs = RecordingSession.clients[-1]
    assert name == "bedrock-runtime" and kwargs["region_name"] == "ap-south-1"
    assert kwargs["config"].read_timeout == 42 and kwargs["config"].retries["max_attempts"] == 5


def test_credentials_are_not_rechecked_within_the_ttl_but_are_after_a_failure(monkeypatch):
    RecordingSession.clients, RecordingSession.checks = [], 0
    monkeypatch.setattr(bedrock.boto3, "Session", RecordingSession)
    settings = Settings(aws_check_ttl_s=60, _env_file=None)
    BedrockLLM(settings)
    BedrockLLM(settings)
    assert RecordingSession.checks == 1                      # the second client reused the first check
    llm = make([], monkeypatch)
    llm.client = type("Boom", (), {"converse_stream": lambda self, **kw: (_ for _ in ()).throw(ClientError({"Error": {"Code": "ExpiredTokenException"}}, "x"))})()
    llm.region = "us-west-2"
    bedrock._CHECKED_AT[(None, "us-west-2")] = 1e12
    with pytest.raises(LLMError):
        list(llm.stream("m", [], [], [], 100))
    assert (None, "us-west-2") not in bedrock._CHECKED_AT   # so the next client checks again
