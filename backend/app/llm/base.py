"""The contract between the agent and a model provider.

The agent (app/agent/) only ever talks to an `LLM`. A provider is one module in this package that implements `LLM`
and is registered in `factory.PROVIDERS`. To add a provider: write the module, add one line to `PROVIDERS`, then point
a model at it in the settings (`models`, see config.py). Nothing in the agent changes.

One neutral shape is used for everything that crosses this boundary. It is the "content block" shape of the Amazon
Bedrock Converse API, which maps closely onto the Anthropic and OpenAI formats. An adapter translates it to and from
its provider's own format.

Input
    system    list of blocks: {"text": str}, optionally followed by {"cachePoint": {"type": "default"}}.
    messages  list of {"role": "user" | "assistant", "content": [blocks]}. Blocks:
                {"text": str}
                {"toolUse": {"toolUseId": str, "name": str, "input": dict}}
                {"toolResult": {"toolUseId": str, "content": [{"text": str}], "status": "success" | "error"}}
                {"reasoningContent": ...}  opaque: produced by the adapter, replayed to it unchanged within one turn
                {"cachePoint": ...}        a hint; adapters without prompt caching ignore it
    tools     list of {"toolSpec": {"name", "description", "inputSchema": {"json": <JSON schema>}}}, optionally
              followed by a cachePoint.
Output (events yielded by `stream`, in this order)
    text_delta       the answer, in pieces
    thinking_delta   a summary of the model's reasoning, in pieces. A provider without reasoning never yields it.
    tool_progress    a long tool call is still being written (name, size so far, the "path" if already visible)
    message          exactly once, last: the complete assistant message, why it stopped, and token usage, plus
                     `invalid_tool_calls` when a tool call's arguments were not valid JSON, so the agent can tell
                     the model instead of running the tool with empty arguments

Rules for an implementation
    * Turn every provider failure into `LLMError` with a message the user can act on. Never leak SDK exceptions
      or secrets.
    * Building the client (see factory.py) checks that credentials work, so a bad key fails before the first request.
    * `stop_reason` is one of "end_turn", "tool_use" or "max_tokens". Map the provider's own values onto these.
    * `usage` uses the keys inputTokens, outputTokens, cacheReadInputTokens, cacheWriteInputTokens. Leave out what the
      provider does not report.
"""
from __future__ import annotations

from collections.abc import Iterator
from typing import Literal, NotRequired, Protocol, TypedDict


class LLMError(Exception):
    """An error whose message is safe and useful to show to the user."""


class TextDelta(TypedDict):
    type: Literal["text_delta"]
    text: str


class ThinkingDelta(TypedDict):
    type: Literal["thinking_delta"]
    text: str


class ToolProgress(TypedDict):
    type: Literal["tool_progress"]
    id: str
    name: str
    chars: int
    path: str | None


class Usage(TypedDict, total=False):
    inputTokens: int
    outputTokens: int
    cacheReadInputTokens: int
    cacheWriteInputTokens: int


class FinalMessage(TypedDict):
    type: Literal["message"]
    content: list[dict]
    stop_reason: Literal["end_turn", "tool_use", "max_tokens"]
    usage: Usage
    # Tool calls whose arguments the provider could not parse, by toolUseId, with the reason. Their `input` is {}.
    invalid_tool_calls: NotRequired[dict[str, str]]


LLMEvent = TextDelta | ThinkingDelta | ToolProgress | FinalMessage


class LLM(Protocol):
    def stream(
        self,
        model_id: str,
        system: list[dict],
        messages: list[dict],
        tools: list[dict],
        max_tokens: int,
    ) -> Iterator[LLMEvent]:
        """Run one model call and yield events as they arrive. See the module docstring for the shapes."""
        ...
