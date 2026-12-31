"""The agent loop: call the model, run the tools it asks for, repeat until it answers.

`run_agent` is the entry point. It returns the events the chat shows (text, thinking, tool calls, edited files, usage).
The work is split into small steps: `_stream_step` talks to the model, `_run_tools` runs what it asked for.
"""
from __future__ import annotations

import logging
from collections.abc import Iterator

from app.agent.context import build_messages, normalize_history
from app.agent.prompts import build_system_prompt
from app.agent.tools import FetchFn, ToolError, ToolSession
from app.config import ModelSpec, Settings
from app.llm.base import LLM
from app.mcp_bridge import McpBridge
from app.schemas import ChatRequest
from app.workspace import Workspace

log = logging.getLogger("moatbook.agent")

CACHE_POINT = {"cachePoint": {"type": "default"}}
CONTINUE_PROMPT = "Continue exactly where you stopped. Do not repeat anything you already wrote."
CUT_OFF_MESSAGE = (
    "Error: your reply was cut off before this tool call was complete, so it was not run. "
    "Call it again with less content per call (for example, write a long file in several smaller edit_file calls)."
)


# ------------------------------------------------------------------------------------- the conversation
def _size(messages: list[dict]) -> int:
    total = 0
    for m in messages:
        for block in m["content"]:
            if "text" in block:
                total += len(block["text"])
            elif "toolResult" in block:
                total += sum(len(c.get("text", "")) for c in block["toolResult"]["content"])
            elif "toolUse" in block:
                total += len(str(block["toolUse"]["input"]))
    return total


def shrink_history(messages: list[dict], settings: Settings) -> None:
    """Keep long tool-heavy runs inside the context window: when the conversation is over budget, replace the
    oldest tool results (never the most recent messages) with a short stub. Trimmed results stay trimmed, so the
    prompt prefix is stable from one step to the next and keeps hitting the cache."""
    budget, stub = settings.agent_history_budget_chars, settings.agent_stub_chars
    if _size(messages) <= budget:
        return
    for m in messages[: max(len(messages) - settings.agent_keep_recent_messages, 0)]:
        for block in m["content"]:
            result = block.get("toolResult")
            if not result:
                continue
            text = "".join(c.get("text", "") for c in result["content"])
            if len(text) > stub + 100:
                result["content"] = [{"text": text[:stub] + "\n[older tool output trimmed to save space; call the tool again if you need it]"}]
                if _size(messages) <= budget:
                    return


def with_cache_point(messages: list[dict]) -> list[dict]:
    """Mark the end of the conversation so the next step reuses everything before it from the prompt cache."""
    last = messages[-1]
    return [*messages[:-1], {**last, "content": [*last["content"], CACHE_POINT]}]


# ------------------------------------------------------------------------------------- token counts
class Usage:
    """Tokens used by all the model calls of one question."""

    def __init__(self) -> None:
        self.input = self.output = self.cache_read = self.cache_write = 0

    def add(self, usage: dict) -> None:
        self.input += usage.get("inputTokens", 0)
        self.output += usage.get("outputTokens", 0)
        self.cache_read += usage.get("cacheReadInputTokens", 0)
        self.cache_write += usage.get("cacheWriteInputTokens", 0)

    def event(self, model_key: str) -> dict:
        return {
            "type": "usage", "input": self.input, "output": self.output,
            "cache_read": self.cache_read, "cache_write": self.cache_write, "model": model_key,
        }


# ------------------------------------------------------------------------------------- one question
class AgentRun:
    """One question: the model is called again and again until it answers or runs out of steps."""

    def __init__(self, llm: LLM, settings: Settings, spec: ModelSpec, model_key: str,
                 messages: list[dict], session: ToolSession) -> None:
        self.llm, self.settings, self.spec, self.model_key = llm, settings, spec, model_key
        self.messages, self.session = messages, session
        # The system prompt and tool schemas are identical on every call, so they are cached.
        self.system = [{"text": build_system_prompt()}, CACHE_POINT]
        self.tools = session.specs() + [CACHE_POINT]
        self.usage = Usage()
        self.continuations = 0
        self.emitted_text = False       # something was already written, so later text starts a new paragraph
        self.emitted_thinking = False
        self.joining = False            # the next text continues a reply that was cut off: no paragraph break

    def events(self) -> Iterator[dict]:
        for _step in range(self.settings.max_agent_steps):
            shrink_history(self.messages, self.settings)
            final = yield from self._stream_step()
            if final is None:
                yield {"type": "error", "message": "The model returned no response."}
                return
            self.usage.add(final.get("usage", {}))
            tool_uses = [b["toolUse"] for b in final["content"] if "toolUse" in b]
            cut_off = final["stop_reason"] == "max_tokens"
            has_output = any("text" in b or "toolUse" in b for b in final["content"])
            # A reply that is only reasoning (cut off while thinking) has nothing to continue from, so it is not kept.
            if has_output:
                self.messages.append({"role": "assistant", "content": final["content"]})
            if cut_off and not tool_uses and has_output and self._continue_reply():
                continue
            if cut_off and not tool_uses:
                yield {"type": "error", "message": "The reply hit the length limit and was cut off. Press Continue to resume it, or ask for a shorter version."}
            if not tool_uses or (final["stop_reason"] != "tool_use" and not cut_off):
                yield self.usage.event(self.model_key)
                return
            # The model client lists tool calls whose arguments were not valid JSON (see _tool_block in llm/bedrock.py).
            results = yield from self._run_tools(tool_uses, cut_off, final.get("invalid_tool_calls", {}))
            self.messages.append({"role": "user", "content": results})
        yield {"type": "error", "message": f"Stopped after {self.settings.max_agent_steps} tool steps without a final answer. Try a narrower question."}
        yield self.usage.event(self.model_key)

    def _continue_reply(self) -> bool:
        """Ask the model to carry on after a reply cut off by the output limit. False once it has been asked enough times."""
        if self.continuations >= self.settings.agent_max_continuations:
            return False
        self.continuations += 1
        self.joining = True
        self.messages.append({"role": "user", "content": [{"text": CONTINUE_PROMPT}]})
        return True

    def _stream_step(self) -> Iterator[dict]:
        """One call to the model. Yields what it streams; returns its final message (None if there was none)."""
        final = None
        text_started = thinking_started = False
        for event in self.llm.stream(self.spec.id, self.system, with_cache_point(self.messages), self.tools, self.settings.max_output_tokens):
            kind = event["type"]
            if kind == "text_delta":
                # Text from a later step must not run into the text before the tool calls.
                if self.emitted_text and not text_started and not self.joining:
                    yield {"type": "text_delta", "text": "\n\n"}
                text_started = self.emitted_text = True
                self.joining = False
                yield event
            elif kind == "thinking_delta":
                # Reasoning from a later step is a new paragraph, not a continuation of the previous one.
                if self.emitted_thinking and not thinking_started:
                    yield {"type": "thinking_delta", "text": "\n\n"}
                thinking_started = self.emitted_thinking = True
                yield event
            elif kind == "tool_progress":
                yield event  # a long tool call (e.g. a big file) is still being written
            elif kind == "message":
                final = event
        return final

    def _run_tools(self, tool_uses: list[dict], cut_off: bool, invalid_calls: dict) -> Iterator[dict]:
        """Run each tool the model asked for, yielding what the chat shows. Returns the tool results for the model."""
        results = []
        for tu in tool_uses:
            yield {"type": "tool_start", "id": tu["toolUseId"], "name": tu["name"], "input": tu["input"]}
            output, ok = self._run_tool(tu, cut_off, invalid_calls)
            first_line = output.strip().splitlines()[0] if output.strip() else ""
            yield {"type": "tool_end", "id": tu["toolUseId"], "name": tu["name"], "ok": ok, "summary": first_line[: self.settings.tool_summary_chars]}
            yield from self._changes()
            results.append({
                "toolResult": {
                    "toolUseId": tu["toolUseId"],
                    "content": [{"text": output}],
                    "status": "success" if ok else "error",
                }
            })
        return results

    def _run_tool(self, tu: dict, cut_off: bool, invalid_calls: dict) -> tuple[str, bool]:
        """(the text for the model, whether the tool succeeded). A tool problem becomes text the model can react to."""
        try:
            if cut_off:
                raise ToolError(CUT_OFF_MESSAGE.removeprefix("Error: "))
            if tu["toolUseId"] in invalid_calls:
                raise ToolError(f"{invalid_calls[tu['toolUseId']]}. Call the tool again with valid JSON arguments.")
            return self.session.run(tu["name"], tu["input"]), True
        except ToolError as exc:
            return f"Error: {exc}", False
        except Exception:  # noqa: BLE001 - never let a tool bug kill the chat
            log.exception("tool %s failed", tu["name"])
            return "Error: the tool failed unexpectedly.", False

    def _changes(self) -> Iterator[dict]:
        """The files a tool just changed, and the edits to show as diffs."""
        if self.session.changed:
            yield {"type": "files_changed", "paths": self.session.changed}
            self.session.changed = []
        for result in self.session.edits:
            yield result.event()
        self.session.edits = []


def run_agent(
    ws: Workspace,
    llm: LLM,
    settings: Settings,
    req: ChatRequest,
    mcp: McpBridge | None = None,
    fetch: FetchFn | None = None,
) -> Iterator[dict]:
    model_key = req.model or settings.default_model
    spec = settings.models.get(model_key)
    if spec is None:
        yield {"type": "error", "message": f"Unknown model '{model_key}'."}
        return
    try:
        messages = build_messages(ws, settings, req)
    except ValueError as exc:
        yield {"type": "error", "message": str(exc)}
        return
    history = normalize_history(req.messages)
    session = ToolSession(ws, settings, mcp, fetch, user_message=history[-1].text if history else "")
    yield from AgentRun(llm, settings, spec, model_key, messages, session).events()
