"""Connects the (synchronous) agent loop to an MCP server over stdio.

The MCP SDK is async, the agent loop runs in a worker thread. The bridge owns a background
event loop with one long-lived MCP session and exposes plain blocking calls.
"""
from __future__ import annotations

import asyncio
import logging
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.config import Settings

log = logging.getLogger("moatbook.mcp")



class McpUnavailable(Exception):
    """The MCP server is not running or did not answer."""


def default_screener_command() -> tuple[str, list[str]]:
    """The screener-mcp entry point installed next to this Python interpreter."""
    exe = Path(sys.executable).parent / "screener-mcp"
    if exe.exists():
        return str(exe), []
    found = shutil.which("screener-mcp")
    if found:
        return found, []
    return sys.executable, ["-m", "screener_mcp"]


class McpBridge:
    def __init__(self, command: str, args: list[str], allow: set[str], settings: Settings) -> None:
        self.command, self.args, self.allow, self.settings = command, args, allow, settings
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._session: ClientSession | None = None
        self._stop: asyncio.Event | None = None
        self._ready = threading.Event()
        self._specs: list[dict] = []
        self._error: str | None = None
        self._last_start = 0.0
        self._lock = threading.Lock()

    # ----- lifecycle -----
    def start(self) -> None:
        """Start the server in the background; returns immediately."""
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._ready.clear()
            self._error = None
            self._session = None
            self._last_start = time.monotonic()
            self._thread = threading.Thread(target=self._run, name="mcp-bridge", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        loop, stop = self._loop, self._stop
        if loop and stop and loop.is_running():
            loop.call_soon_threadsafe(stop.set)
        if self._thread:
            self._thread.join(timeout=5)

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        try:
            loop.run_until_complete(self._main())
        except Exception as exc:  # noqa: BLE001
            self._error = self._error or f"{type(exc).__name__}: {exc}"
            log.warning("MCP server stopped: %s", self._error)
        finally:
            self._session = None
            self._ready.set()
            loop.close()

    async def _main(self) -> None:
        params = StdioServerParameters(command=self.command, args=self.args)
        self._stop = asyncio.Event()
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                self._specs = [self._to_spec(t) for t in sorted(tools, key=lambda t: t.name) if t.name in self.allow]
                missing = self.allow - {t.name for t in tools}
                if missing:
                    log.warning("MCP server does not offer expected tools: %s", sorted(missing))
                self._session = session
                log.info("MCP ready with %d tools", len(self._specs))
                self._ready.set()
                await self._stop.wait()

    def _to_spec(self, tool: Any) -> dict:
        schema = dict(tool.input_schema if hasattr(tool, "input_schema") else tool.inputSchema)
        schema.setdefault("type", "object")
        schema.setdefault("properties", {})
        desc = (tool.description or tool.name).strip()
        if len(desc) > self.settings.mcp_description_chars:
            desc = desc[: self.settings.mcp_description_chars] + "..."
        return {"toolSpec": {"name": tool.name, "description": desc, "inputSchema": {"json": schema}}}

    # ----- status -----
    def wait_ready(self, timeout: float | None = None) -> bool:
        self._ready.wait(self.settings.mcp_startup_wait_s if timeout is None else timeout)
        return self._session is not None

    def maybe_restart(self) -> None:
        """If the server died, try again (at most once per cooldown)."""
        alive = self._thread is not None and self._thread.is_alive()
        if not alive and time.monotonic() - self._last_start > self.settings.mcp_restart_cooldown_s:
            log.info("restarting MCP server")
            self.start()

    @property
    def status(self) -> str:
        if self._session is not None:
            return "ready"
        if self._thread is not None and self._thread.is_alive() and not self._ready.is_set():
            return "starting"
        return f"unavailable: {self._error or 'not running'}"

    def specs(self) -> list[dict]:
        return list(self._specs) if self._session is not None else []

    # ----- calls -----
    def call(self, name: str, arguments: dict, timeout: float | None = None) -> tuple[str, bool]:
        """Return (text, is_error). `timeout` defaults to the data_call_timeout_s setting."""
        timeout = self.settings.data_call_timeout_s if timeout is None else timeout
        session, loop = self._session, self._loop
        if session is None or loop is None:
            raise McpUnavailable(f"The data service is {self.status}.")
        if name not in self.allow:
            raise McpUnavailable(f"Tool not available: {name}")
        future = asyncio.run_coroutine_threadsafe(session.call_tool(name, arguments), loop)
        try:
            result = future.result(timeout)
        except TimeoutError as exc:
            future.cancel()
            raise McpUnavailable(f"{name} timed out after {int(timeout)}s.") from exc
        except Exception as exc:  # noqa: BLE001
            raise McpUnavailable(f"{name} failed: {exc}") from exc
        text = "\n".join(getattr(c, "text", "") for c in result.content if getattr(c, "text", None))
        is_error = bool(getattr(result, "is_error", None) or getattr(result, "isError", None))
        return text, is_error
