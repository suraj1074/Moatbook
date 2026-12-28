"""Starts the real screener-mcp subprocess. Listing tools needs no network."""
import pytest

from app.agent.registry import SCREENER_TOOLS
from app.mcp_bridge import McpBridge, McpUnavailable, default_screener_command


@pytest.fixture(scope="module")
def bridge():
    command, args = default_screener_command()
    b = McpBridge(command, args, SCREENER_TOOLS)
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
    b = McpBridge("/nonexistent/binary", [], SCREENER_TOOLS)
    b.start()
    assert not b.wait_ready(timeout=10)
    assert b.status.startswith("unavailable")
    assert b.specs() == []
    with pytest.raises(McpUnavailable):
        b.call("get_financials", {"symbol": "TCS"})
