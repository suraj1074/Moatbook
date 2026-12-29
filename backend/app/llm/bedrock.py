"""Streaming Claude client on the Amazon Bedrock Converse API."""
from __future__ import annotations

import json
import re
import time
from collections.abc import Iterator
from typing import Any, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError, ProfileNotFound


PROGRESS_INTERVAL_S = 0.4   # how often to report a tool call that is still being written
PATH_RE = re.compile(r'"path"\s*:\s*"([^"]{1,300})"')


class LLMError(Exception):
    """An error whose message is safe and useful to show to the user."""


class LLM(Protocol):
    def stream(
        self,
        model_id: str,
        system: list[dict],
        messages: list[dict],
        tools: list[dict],
        max_tokens: int,
    ) -> Iterator[dict]:
        """Yield {"type": "text_delta", "text": str} and {"type": "thinking_delta", "text": str} events,
        then one final {"type": "message", "content": [...], "stop_reason": str, "usage": dict}."""
        ...


def _refresh_hint(profile: str | None) -> str:
    if profile:
        return f"Update the credentials for AWS profile '{profile}' (for SSO: aws sso login --profile {profile}) and try again."
    return "Refresh your AWS credentials (or set MOATBOOK_AWS_PROFILE to use a named profile) and try again."


def _friendly(err: Exception, profile: str | None = None) -> LLMError:
    if isinstance(err, ProfileNotFound):
        return LLMError(f"AWS profile '{profile}' was not found. Check MOATBOOK_AWS_PROFILE against ~/.aws/config.")
    if isinstance(err, NoCredentialsError):
        return LLMError(f"No AWS credentials found. {_refresh_hint(profile)}")
    if isinstance(err, ClientError):
        code = err.response.get("Error", {}).get("Code", "")
        msg = err.response.get("Error", {}).get("Message", str(err))
        if code in {"ExpiredTokenException", "ExpiredToken", "UnrecognizedClientException", "InvalidSignatureException"}:
            return LLMError(f"AWS credentials expired or invalid. {_refresh_hint(profile)}")
        if code == "AccessDeniedException":
            return LLMError(f"Bedrock access denied for this model: {msg}")
        if code in {"ThrottlingException", "ServiceQuotaExceededException"}:
            return LLMError("Bedrock is throttling requests. Wait a moment and retry.")
        if code == "ValidationException":
            return LLMError(f"Bedrock rejected the request: {msg}")
        return LLMError(f"Bedrock error ({code}): {msg}")
    return LLMError(f"Could not reach Bedrock: {err}")


def check_credentials(session: boto3.Session, region: str, profile: str | None = None) -> None:
    """Raise LLMError unless the session holds working AWS credentials.

    Uses sts:GetCallerIdentity, which any valid credentials may call and which needs no IAM permission.
    """
    try:
        if session.get_credentials() is None:
            raise NoCredentialsError()
        session.client(
            "sts", region_name=region, config=Config(connect_timeout=5, read_timeout=10, retries={"max_attempts": 1})
        ).get_caller_identity()
    except (ClientError, BotoCoreError) as err:
        # SSO sessions that have lapsed surface as BotoCoreError subclasses (e.g. TokenRetrievalError).
        if isinstance(err, (ClientError, NoCredentialsError, ProfileNotFound)):
            raise _friendly(err, profile) from err
        raise LLMError(f"AWS credentials could not be used: {err}. {_refresh_hint(profile)}") from err


# Claude 5 models think adaptively by default but return the reasoning text empty ("display": "omitted").
# Asking for summaries is what makes the reasoning arrive, so the UI can show it while the model works.
THINKING_FIELDS = {"thinking": {"type": "adaptive", "display": "summarized"}}
class BedrockLLM:
    show_thinking = True
    def __init__(self, region: str | None = None, profile: str | None = None, show_thinking: bool = True) -> None:
        # profile=None falls back to boto3's chain, which honours the AWS_PROFILE environment variable.
        try:
            session = boto3.Session(profile_name=profile)
        except ProfileNotFound as err:
            raise _friendly(err, profile) from err
        region = region or session.region_name or "us-west-2"
        self.profile = profile
        self.show_thinking = show_thinking
        # Verify the credentials before any Bedrock call. A new client is built per request,
        # so refreshed credentials are picked up without a restart.
        check_credentials(session, region, profile)
        self.client = session.client(
            "bedrock-runtime",
            region_name=region,
            config=Config(read_timeout=300, retries={"max_attempts": 3, "mode": "standard"}),
        )

    def stream(
        self,
        model_id: str,
        system: list[dict],
        messages: list[dict],
        tools: list[dict],
        max_tokens: int,
    ) -> Iterator[dict]:
        kwargs: dict[str, Any] = {
            "modelId": model_id,
            "system": system,
            "messages": messages,
            "inferenceConfig": {"maxTokens": max_tokens},
        }
        if tools:
            kwargs["toolConfig"] = {"tools": tools}
        if self.show_thinking:
            kwargs["additionalModelRequestFields"] = THINKING_FIELDS
        try:
            response = self.client.converse_stream(**kwargs)
            blocks: dict[int, dict] = {}
            last_progress = 0.0
            stop_reason = "end_turn"
            usage: dict = {}
            for event in response["stream"]:
                if "contentBlockStart" in event:
                    start = event["contentBlockStart"]
                    tool = start.get("start", {}).get("toolUse")
                    if tool:
                        blocks[start["contentBlockIndex"]] = {
                            "kind": "toolUse", "toolUseId": tool["toolUseId"], "name": tool["name"], "raw": "",
                        }
                        last_progress = time.monotonic()
                        yield {"type": "tool_progress", "id": tool["toolUseId"], "name": tool["name"], "chars": 0, "path": None}
                elif "contentBlockDelta" in event:
                    d = event["contentBlockDelta"]
                    idx, delta = d["contentBlockIndex"], d["delta"]
                    if "reasoningContent" in delta:
                        part = delta["reasoningContent"]
                        blk = blocks.setdefault(idx, {"kind": "reasoning", "text": "", "signature": None, "redacted": None})
                        if part.get("text"):
                            blk["text"] += part["text"]
                            yield {"type": "thinking_delta", "text": part["text"]}
                        if part.get("signature"):
                            blk["signature"] = part["signature"]
                        if part.get("redactedContent"):
                            blk["redacted"] = part["redactedContent"]
                    elif "text" in delta:
                        blk = blocks.setdefault(idx, {"kind": "text", "text": ""})
                        blk["text"] += delta["text"]
                        yield {"type": "text_delta", "text": delta["text"]}
                    elif "toolUse" in delta and idx in blocks:
                        blk = blocks[idx]
                        blk["raw"] += delta["toolUse"].get("input", "")
                        now = time.monotonic()
                        if now - last_progress >= PROGRESS_INTERVAL_S:
                            last_progress = now
                            m = PATH_RE.search(blk["raw"])
                            yield {
                                "type": "tool_progress", "id": blk["toolUseId"], "name": blk["name"],
                                "chars": len(blk["raw"]), "path": m.group(1) if m else None,
                            }
                elif "messageStop" in event:
                    stop_reason = event["messageStop"].get("stopReason", "end_turn")
                elif "metadata" in event:
                    usage = event["metadata"].get("usage", {})
        except (ClientError, BotoCoreError) as err:
            raise _friendly(err) from err

        content: list[dict] = []
        for idx in sorted(blocks):
            blk = blocks[idx]
            if blk["kind"] == "text":
                if blk["text"].strip():
                    content.append({"text": blk["text"]})
            elif blk["kind"] == "reasoning":
                # Sent back unchanged with the tool results, as Claude requires; without a signature it cannot be.
                if blk["redacted"]:
                    content.append({"reasoningContent": {"redactedContent": blk["redacted"]}})
                elif blk["signature"]:
                    content.append({"reasoningContent": {"reasoningText": {"text": blk["text"], "signature": blk["signature"]}}})
            else:
                try:
                    tool_input = json.loads(blk["raw"]) if blk["raw"].strip() else {}
                except json.JSONDecodeError:
                    tool_input = {}
                content.append({"toolUse": {"toolUseId": blk["toolUseId"], "name": blk["name"], "input": tool_input}})
        yield {"type": "message", "content": content, "stop_reason": stop_reason, "usage": usage}
