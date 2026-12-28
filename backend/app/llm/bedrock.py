"""Streaming Claude client on the Amazon Bedrock Converse API."""
from __future__ import annotations

import json
import re
import time
from collections.abc import Iterator
from typing import Any, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError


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
        """Yield {"type": "text_delta", "text": str} events, then one final
        {"type": "message", "content": [...], "stop_reason": str, "usage": dict}."""
        ...


def _friendly(err: Exception) -> LLMError:
    if isinstance(err, NoCredentialsError):
        return LLMError("No AWS credentials found. Refresh your AWS credentials and try again.")
    if isinstance(err, ClientError):
        code = err.response.get("Error", {}).get("Code", "")
        msg = err.response.get("Error", {}).get("Message", str(err))
        if code in {"ExpiredTokenException", "ExpiredToken", "UnrecognizedClientException", "InvalidSignatureException"}:
            return LLMError("AWS credentials expired or invalid. Refresh your AWS credentials and try again.")
        if code == "AccessDeniedException":
            return LLMError(f"Bedrock access denied for this model: {msg}")
        if code in {"ThrottlingException", "ServiceQuotaExceededException"}:
            return LLMError("Bedrock is throttling requests. Wait a moment and retry.")
        if code == "ValidationException":
            return LLMError(f"Bedrock rejected the request: {msg}")
        return LLMError(f"Bedrock error ({code}): {msg}")
    return LLMError(f"Could not reach Bedrock: {err}")


class BedrockLLM:
    def __init__(self, region: str | None = None) -> None:
        region = region or boto3.Session().region_name or "us-west-2"
        # A new client per request, so refreshed credentials are picked up without a restart.
        self.client = boto3.client(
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
                    if "text" in delta:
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
            else:
                try:
                    tool_input = json.loads(blk["raw"]) if blk["raw"].strip() else {}
                except json.JSONDecodeError:
                    tool_input = {}
                content.append({"toolUse": {"toolUseId": blk["toolUseId"], "name": blk["name"], "input": tool_input}})
        yield {"type": "message", "content": content, "stop_reason": stop_reason, "usage": usage}
