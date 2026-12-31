"""Amazon Bedrock provider: streams Claude through the Converse API. Implements the `LLM` contract in base.py."""
from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Iterator
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError, ProfileNotFound

from app.config import Settings
from app.llm.base import LLMError, LLMEvent

log = logging.getLogger("moatbook.llm")

PROGRESS_INTERVAL_S = 0.4   # how often to report a tool call that is still being written
PATH_RE = re.compile(r'"path"\s*:\s*"([^"]{1,300})"')

# Claude 5 models think adaptively by default but return the reasoning text empty ("display": "omitted").
# Asking for summaries is what makes the reasoning arrive, so the UI can show it while the model works.
THINKING = {"type": "adaptive", "display": "summarized"}

# When the credentials were last confirmed to work, by (profile, region). See BedrockLLM._verify_credentials.
_CHECKED_AT: dict[tuple[str | None, str], float] = {}

_EXPIRED = {"ExpiredTokenException", "ExpiredToken", "UnrecognizedClientException", "InvalidSignatureException"}
_BUSY = {"ThrottlingException", "ServiceQuotaExceededException"}
_UNAVAILABLE = {"ServiceUnavailableException", "InternalServerException", "ModelNotReadyException"}


# ----------------------------------------------------------------------------------------------- errors


def _refresh_hint(profile: str | None) -> str:
    if profile:
        return f"Update the credentials for AWS profile '{profile}' (for SSO: aws sso login --profile {profile}) and try again."
    return "Refresh your AWS credentials (or set MOATBOOK_AWS_PROFILE to use a named profile) and try again."


def _friendly(err: Exception, profile: str | None = None) -> LLMError:
    """Turn an AWS or boto3 error into a message the user can act on."""
    if isinstance(err, ProfileNotFound):
        return LLMError(f"AWS profile '{profile}' was not found. Check MOATBOOK_AWS_PROFILE against ~/.aws/config.")
    if isinstance(err, NoCredentialsError):
        return LLMError(f"No AWS credentials found. {_refresh_hint(profile)}")
    if isinstance(err, ClientError):
        code = err.response.get("Error", {}).get("Code", "")
        msg = err.response.get("Error", {}).get("Message", str(err))
        if code in _EXPIRED:
            return LLMError(f"AWS credentials expired or invalid. {_refresh_hint(profile)}")
        if code == "AccessDeniedException":
            return LLMError(f"Bedrock access denied for this model: {msg}")
        if code in _BUSY:
            return LLMError("Bedrock is throttling requests. Wait a moment and retry.")
        if code in _UNAVAILABLE:
            return LLMError("Bedrock is temporarily unavailable. Wait a moment and retry.")
        if code == "ModelTimeoutException":
            return LLMError("The model took too long to respond. Try again, or ask a narrower question.")
        if code == "ModelStreamErrorException":
            return LLMError("The model's reply was interrupted. Try again.")
        if code == "ResourceNotFoundException":
            return LLMError(f"Bedrock could not find that model ({msg}). Check its id in MOATBOOK_MODELS and that it is enabled for your account and region.")
        if code == "ValidationException":
            return LLMError(f"Bedrock rejected the request: {msg}")
        return LLMError(f"Bedrock error ({code}): {msg}")
    return LLMError(f"Could not reach Bedrock: {err}")


def check_credentials(session: boto3.Session, region: str, profile: str | None = None, timeout_s: int = 10) -> None:
    """Raise LLMError unless the session holds working AWS credentials.

    Uses sts:GetCallerIdentity, which any valid credentials may call and which needs no IAM permission.
    """
    try:
        if session.get_credentials() is None:
            raise NoCredentialsError()
        session.client(
            "sts", region_name=region, config=Config(connect_timeout=timeout_s, read_timeout=timeout_s, retries={"max_attempts": 1})
        ).get_caller_identity()
    except (ClientError, BotoCoreError) as err:
        # SSO sessions that have lapsed surface as BotoCoreError subclasses (e.g. TokenRetrievalError).
        if isinstance(err, (ClientError, NoCredentialsError, ProfileNotFound)):
            raise _friendly(err, profile) from err
        raise LLMError(f"AWS credentials could not be used: {err}. {_refresh_hint(profile)}") from err


# ------------------------------------------------------------------------------------- reading a reply


class _Reply:
    """Collects one streamed reply from Bedrock.

    `handle` takes the raw stream events one at a time and yields what the user can see right away (text,
    thinking, tool progress). `message` builds the complete assistant message once the stream has ended.
    """

    def __init__(self) -> None:
        self.blocks: dict[int, dict] = {}   # content block index -> what has arrived of it so far
        self.stop_reason = "end_turn"
        self.usage: dict = {}
        self._last_progress = 0.0

    def handle(self, event: dict) -> Iterator[LLMEvent]:
        if "contentBlockStart" in event:
            yield from self._block_start(event["contentBlockStart"])
        elif "contentBlockDelta" in event:
            yield from self._block_delta(event["contentBlockDelta"])
        elif "messageStop" in event:
            self.stop_reason = event["messageStop"].get("stopReason", "end_turn")
        elif "metadata" in event:
            self.usage = event["metadata"].get("usage", {})

    # -- while streaming

    def _block_start(self, start: dict) -> Iterator[LLMEvent]:
        tool = start.get("start", {}).get("toolUse")
        if not tool:
            return
        self.blocks[start["contentBlockIndex"]] = {"kind": "toolUse", "toolUseId": tool["toolUseId"], "name": tool["name"], "raw": ""}
        self._last_progress = time.monotonic()
        yield {"type": "tool_progress", "id": tool["toolUseId"], "name": tool["name"], "chars": 0, "path": None}

    def _block_delta(self, d: dict) -> Iterator[LLMEvent]:
        index, delta = d["contentBlockIndex"], d["delta"]
        if "reasoningContent" in delta:
            yield from self._reasoning(index, delta["reasoningContent"])
        elif "text" in delta:
            yield from self._text(index, delta["text"])
        elif "toolUse" in delta and index in self.blocks:
            yield from self._tool_input(index, delta["toolUse"].get("input", ""))

    def _reasoning(self, index: int, part: dict) -> Iterator[LLMEvent]:
        block = self.blocks.setdefault(index, {"kind": "reasoning", "text": "", "signature": None, "redacted": None})
        if part.get("text"):
            block["text"] += part["text"]
            yield {"type": "thinking_delta", "text": part["text"]}
        if part.get("signature"):
            block["signature"] = part["signature"]
        if part.get("redactedContent"):
            block["redacted"] = part["redactedContent"]

    def _text(self, index: int, text: str) -> Iterator[LLMEvent]:
        block = self.blocks.setdefault(index, {"kind": "text", "text": ""})
        block["text"] += text
        yield {"type": "text_delta", "text": text}

    def _tool_input(self, index: int, fragment: str) -> Iterator[LLMEvent]:
        block = self.blocks[index]
        block["raw"] += fragment
        now = time.monotonic()
        if now - self._last_progress < PROGRESS_INTERVAL_S:
            return
        self._last_progress = now
        found = PATH_RE.search(block["raw"])
        yield {
            "type": "tool_progress", "id": block["toolUseId"], "name": block["name"],
            "chars": len(block["raw"]), "path": found.group(1) if found else None,
        }

    # -- when the stream has ended

    def message(self) -> dict:
        content: list[dict] = []
        invalid_tool_calls: dict[str, str] = {}
        for index in sorted(self.blocks):
            block = self.blocks[index]
            if block["kind"] == "text":
                finished = _text_block(block)
            elif block["kind"] == "reasoning":
                finished = _reasoning_block(block)
            else:
                finished = _tool_block(block, invalid_tool_calls)
            if finished:
                content.append(finished)
        message: dict = {"type": "message", "content": content, "stop_reason": self.stop_reason, "usage": self.usage}
        if invalid_tool_calls:
            message["invalid_tool_calls"] = invalid_tool_calls
        return message


def _text_block(block: dict) -> dict | None:
    return {"text": block["text"]} if block["text"].strip() else None


def _reasoning_block(block: dict) -> dict | None:
    """Reasoning is sent back unchanged with the tool results, as Claude requires. Without a signature it cannot be."""
    if block["redacted"]:
        return {"reasoningContent": {"redactedContent": block["redacted"]}}
    if block["signature"]:
        return {"reasoningContent": {"reasoningText": {"text": block["text"], "signature": block["signature"]}}}
    return None


def _tool_block(block: dict, invalid_tool_calls: dict[str, str]) -> dict:
    """A tool call whose arguments are not valid JSON keeps empty input and is reported in `invalid_tool_calls`."""
    try:
        tool_input = json.loads(block["raw"]) if block["raw"].strip() else {}
    except json.JSONDecodeError as exc:
        log.warning("tool call %s (%s) had invalid JSON arguments: %s", block["name"], block["toolUseId"], exc)
        invalid_tool_calls[block["toolUseId"]] = f"the arguments were not valid JSON ({exc.msg})"
        tool_input = {}
    return {"toolUse": {"toolUseId": block["toolUseId"], "name": block["name"], "input": tool_input}}


# ------------------------------------------------------------------------------------------ the client


class BedrockLLM:
    """Everything configurable (profile, region, timeouts, thinking) comes from Settings."""

    def __init__(self, settings: Settings) -> None:
        self.profile = settings.aws_profile   # None falls back to boto3's chain, which honours AWS_PROFILE
        self.show_thinking = settings.show_thinking
        self.thinking_effort = settings.thinking_effort
        try:
            session = boto3.Session(profile_name=self.profile)
        except ProfileNotFound as err:
            raise _friendly(err, self.profile) from err
        self.region = settings.aws_region or session.region_name or settings.aws_default_region
        # A new client is built per request, so refreshed credentials are picked up without a restart.
        self._verify_credentials(session, settings)
        self.client = session.client(
            "bedrock-runtime",
            region_name=self.region,
            config=Config(read_timeout=settings.aws_read_timeout_s, retries={"max_attempts": settings.aws_max_attempts, "mode": "standard"}),
        )

    def _verify_credentials(self, session: boto3.Session, settings: Settings) -> None:
        """Fail early with a clear message. Skipped when the check passed less than aws_check_ttl_s ago, so a
        conversation does not pay a round trip to AWS STS on every message. A failed model call clears it."""
        key = (self.profile, self.region)
        if time.monotonic() - _CHECKED_AT.get(key, float("-inf")) < settings.aws_check_ttl_s:
            return
        check_credentials(session, self.region, self.profile, settings.aws_check_timeout_s)
        _CHECKED_AT[key] = time.monotonic()

    def stream(
        self,
        model_id: str,
        system: list[dict],
        messages: list[dict],
        tools: list[dict],
        max_tokens: int,
    ) -> Iterator[LLMEvent]:
        reply = _Reply()
        try:
            response = self.client.converse_stream(**self._request(model_id, system, messages, tools, max_tokens))
            for event in response["stream"]:
                yield from reply.handle(event)
        except (ClientError, BotoCoreError) as err:
            _CHECKED_AT.pop((self.profile, self.region), None)   # look at the credentials again on the next request
            raise _friendly(err, self.profile) from err
        yield reply.message()

    def _request(self, model_id: str, system: list[dict], messages: list[dict], tools: list[dict], max_tokens: int) -> dict[str, Any]:
        request: dict[str, Any] = {
            "modelId": model_id,
            "system": system,
            "messages": messages,
            "inferenceConfig": {"maxTokens": max_tokens},
        }
        if tools:
            request["toolConfig"] = {"tools": tools}
        if self.show_thinking:
            request["additionalModelRequestFields"] = self._thinking_fields()
        return request

    def _thinking_fields(self) -> dict[str, Any]:
        fields: dict[str, Any] = {"thinking": THINKING}
        if self.thinking_effort:
            fields["output_config"] = {"effort": self.thinking_effort}
        return fields
