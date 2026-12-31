"""Starts the real screener-mcp subprocess. Listing tools needs no network."""
from types import SimpleNamespace

import pytest

from app.agent.tools.screener import SCREENER_TOOLS
from app.config import Settings
from app.mcp_bridge import McpBridge, McpUnavailable, default_screener_command


@pytest.fixture(scope="module")
def bridge():
    command, args = default_screener_command()
    b = McpBridge(command, args, SCREENER_TOOLS, Settings(_env_file=None))
    b.start()
    assert b.wait_ready(timeout=60), b.status
    yield b
    b.stop()


def test_lists_only_allow_listed_tools(bridge):
    names = {s["toolSpec"]["name"] for s in bridge.specs()}
    assert names == SCREENER_TOOLS
    assert bridge.status == "ready"


def test_specs_are_bedrock_shaped_and_bounded(bridge):
    for spec in bridge.specs():
        tool = spec["toolSpec"]
        assert tool["inputSchema"]["json"]["type"] == "object"
        assert 0 < len(tool["description"]) <= 1203


def test_blocked_tool_cannot_be_called(bridge):
    with pytest.raises(McpUnavailable, match="not available"):
        bridge.call("add_portfolio_stock", {"symbol": "TCS", "quantity": 1, "price": 1})


def test_unavailable_server_reports_status():
    b = McpBridge("/nonexistent/binary", [], SCREENER_TOOLS, Settings(_env_file=None))
    b.start()
    assert not b.wait_ready(timeout=10)
    assert b.status.startswith("unavailable")
    assert b.specs() == []
    with pytest.raises(McpUnavailable):
        b.call("get_financials", {"symbol": "TCS"})


# ------------------------------------------------------------------ the limits come from settings (no subprocess needed)
def test_long_tool_descriptions_are_cut_to_the_configured_length():
    b = McpBridge("x", [], set(), Settings(mcp_description_chars=10, _env_file=None))
    tool = SimpleNamespace(name="t", description="x" * 50, input_schema={})
    assert b._to_spec(tool)["toolSpec"]["description"] == "x" * 10 + "..."


def test_the_startup_wait_comes_from_settings():
    b = McpBridge("x", [], set(), Settings(mcp_startup_wait_s=0, _env_file=None))
    assert b.wait_ready() is False   # never started, and it does not wait the default 20 seconds


def test_a_dead_service_is_restarted_only_after_the_cooldown():
    started = []
    b = McpBridge("x", [], set(), Settings(mcp_restart_cooldown_s=1000, _env_file=None))
    b.start = lambda: started.append(1)   # type: ignore[method-assign]
    b._last_start = 10**9                 # "just started"
    b.maybe_restart()
    assert started == []
    b.settings.mcp_restart_cooldown_s = 0
    b._last_start = 0.0
    b.maybe_restart()
    assert started == [1]
