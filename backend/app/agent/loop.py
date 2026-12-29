"""The agent loop: call the model, run the tools it asks for, repeat until it answers."""
from __future__ import annotations

import logging
from collections.abc import Iterator

from app.agent.context import build_messages, normalize_history
from app.agent.prompts import build_system_prompt
from app.agent.registry import FetchFn, ToolSession
from app.agent.tools import ToolError
from app.config import Settings
from app.downloader import fetch_pdf
from app.llm.bedrock import LLM
from app.mcp_bridge import McpBridge
from app.schemas import ChatRequest
from app.workspace import Workspace

log = logging.getLogger("moatbook.agent")

CACHE_POINT = {"cachePoint": {"type": "default"}}
SUMMARY_CHARS = 160
HISTORY_BUDGET_CHARS = 350_000   # roughly 90k tokens of conversation before old tool output is trimmed
KEEP_RECENT_MESSAGES = 4
STUB_CHARS = 400
CONTINUE_PROMPT = "Continue exactly where you stopped. Do not repeat anything you already wrote."
MAX_CONTINUATIONS = 2
CUT_OFF_MESSAGE = (
    "Error: your reply was cut off before this tool call was complete, so it was not run. "
    "Call it again with less content per call (for example, write a long file in several smaller edit_file calls)."
)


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


def shrink_history(messages: list[dict], budget: int = HISTORY_BUDGET_CHARS) -> None:
    """Keep long tool-heavy runs inside the context window: when the conversation is over budget, replace the
    oldest tool results (never the most recent messages) with a short stub. Trimmed results stay trimmed, so the
    prompt prefix is stable from one step to the next and keeps hitting the cache."""
    if _size(messages) <= budget:
        return
    for m in messages[: max(len(messages) - KEEP_RECENT_MESSAGES, 0)]:
        for block in m["content"]:
            result = block.get("toolResult")
            if not result:
                continue
            text = "".join(c.get("text", "") for c in result["content"])
            if len(text) > STUB_CHARS + 100:
                result["content"] = [{"text": text[:STUB_CHARS] + "\n[older tool output trimmed to save space; call the tool again if you need it]"}]
                if _size(messages) <= budget:
                    return


def with_cache_point(messages: list[dict]) -> list[dict]:
    """Mark the end of the conversation so the next step reuses everything before it from the prompt cache."""
    last = messages[-1]
    return [*messages[:-1], {**last, "content": [*last["content"], CACHE_POINT]}]


def run_agent(
    ws: Workspace,
    llm: LLM,
    settings: Settings,
    req: ChatRequest,
    mcp: McpBridge | None = None,
    fetch: FetchFn = fetch_pdf,
) -> Iterator[dict]:
    model_key = req.model or settings.default_model
    spec = settings.models.get(model_key)
    if spec is None:
        yield {"type": "error", "message": f"Unknown model '{model_key}'."}
        return

    try:
        messages = build_messages(ws, req)
    except ValueError as exc:
        yield {"type": "error", "message": str(exc)}
        return

    history = normalize_history(req.messages)
    session = ToolSession(ws, settings, mcp, fetch, user_text=history[-1].text if history else "")

    # System prompt and tool schemas are identical on every call, so they are cached.
    system = [{"text": build_system_prompt()}, CACHE_POINT]
    tools = session.specs() + [CACHE_POINT]

    totals = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    emitted_text = False
    continuations = 0
    joining = False   # the next text continues a reply that was cut off, so no paragraph break
    emitted_thinking = False

    for _step in range(settings.max_agent_steps):
        final = None
        step_started = False
        thinking_started = False
        shrink_history(messages)
        for event in llm.stream(spec.id, system, with_cache_point(messages), tools, settings.max_output_tokens):
            if event["type"] == "text_delta":
                # Text from a later step must not run into the text before the tool calls.
                if emitted_text and not step_started and not joining:
                    yield {"type": "text_delta", "text": "\n\n"}
                step_started = emitted_text = True
                joining = False
                yield event
            elif event["type"] == "thinking_delta":
                # Reasoning from a later step is a new paragraph, not a continuation of the previous one.
                if emitted_thinking and not thinking_started:
                    yield {"type": "thinking_delta", "text": "\n\n"}
                thinking_started = emitted_thinking = True
                yield event
            elif event["type"] == "tool_progress":
                yield event  # a long tool call (e.g. a big file) is still being written
            elif event["type"] == "message":
                final = event
        if final is None:
            yield {"type": "error", "message": "The model returned no response."}
            return

        usage = final.get("usage", {})
        totals["input"] += usage.get("inputTokens", 0)
        totals["output"] += usage.get("outputTokens", 0)
        totals["cache_read"] += usage.get("cacheReadInputTokens", 0)
        totals["cache_write"] += usage.get("cacheWriteInputTokens", 0)

        tool_uses = [b["toolUse"] for b in final["content"] if "toolUse" in b]
        # A reply that is only reasoning (cut off while thinking) has nothing to continue from, so it is not kept.
        has_output = any("text" in b or "toolUse" in b for b in final["content"])
        if has_output:
            messages.append({"role": "assistant", "content": final["content"]})
        cut_off = final["stop_reason"] == "max_tokens"
        if cut_off and not tool_uses and has_output and continuations < MAX_CONTINUATIONS:
            continuations += 1
            joining = True
            messages.append({"role": "user", "content": [{"text": CONTINUE_PROMPT}]})
            continue
        if cut_off and not tool_uses:
            yield {"type": "error", "message": "The reply hit the length limit and was cut off. Press Continue to resume it, or ask for a shorter version."}
        if (final["stop_reason"] != "tool_use" and not (cut_off and tool_uses)) or not tool_uses:
            yield {"type": "usage", **totals, "model": model_key}
            return

        results = []
        for tu in tool_uses:
            yield {"type": "tool_start", "id": tu["toolUseId"], "name": tu["name"], "input": tu["input"]}
            try:
                if cut_off:
                    raise ToolError(CUT_OFF_MESSAGE.removeprefix("Error: "))
                output, ok = session.run(tu["name"], tu["input"]), True
            except ToolError as exc:
                output, ok = f"Error: {exc}", False
            except Exception:  # noqa: BLE001 - never let a tool bug kill the chat
                log.exception("tool %s failed", tu["name"])
                output, ok = "Error: the tool failed unexpectedly.", False
            first_line = output.strip().splitlines()[0] if output.strip() else ""
            yield {"type": "tool_end", "id": tu["toolUseId"], "name": tu["name"], "ok": ok, "summary": first_line[:SUMMARY_CHARS]}
            if session.changed:
                yield {"type": "files_changed", "paths": session.changed}
                session.changed = []
            for result in session.edits:
                yield result.event()
            session.edits = []
            results.append({
                "toolResult": {
                    "toolUseId": tu["toolUseId"],
                    "content": [{"text": output}],
                    "status": "success" if ok else "error",
                }
            })
        messages.append({"role": "user", "content": results})

    yield {"type": "error", "message": f"Stopped after {settings.max_agent_steps} tool steps without a final answer. Try a narrower question."}
    yield {"type": "usage", **totals, "model": model_key}
