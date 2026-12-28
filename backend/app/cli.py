"""Small helpers run by the Makefile: `python -m app.cli init-workspace | check-bedrock`."""
from __future__ import annotations

import sys

from app.config import get_settings
from app.llm.bedrock import BedrockLLM, LLMError
from app.workspace import Workspace


def init_workspace() -> int:
    root = Workspace(get_settings().workspace).ensure()
    print(f"Workspace ready: {root}")
    return 0


def check_bedrock() -> int:
    settings = get_settings()
    spec = settings.models[settings.default_model]
    try:
        text = ""
        for ev in BedrockLLM(settings.aws_region, settings.aws_profile).stream(
            spec.id, [{"text": "Reply with the single word: ok"}], [{"role": "user", "content": [{"text": "ping"}]}], [], 20
        ):
            if ev["type"] == "text_delta":
                text += ev["text"]
    except LLMError as exc:
        print(f"Bedrock check failed: {exc}")
        return 1
    print(f"Bedrock OK with {spec.label} ({spec.id}): {text.strip()!r}")
    return 0


def migrate_stock(argv: list[str]) -> int:
    """python -m app.cli migrate SYMBOL [--no-backup] [--no-ai]"""
    from app.agent.registry import SCREENER_TOOLS
    from app.mcp_bridge import McpBridge, default_screener_command
    from app.migrate import migrate

    symbols = [a for a in argv if not a.startswith("--")]
    if len(symbols) != 1:
        print("usage: migrate SYMBOL [--no-backup] [--no-ai]")
        return 2
    settings = get_settings()
    ws = Workspace(settings.workspace)
    ws.ensure()
    try:
        llm = None if "--no-ai" in argv else BedrockLLM(settings.aws_region, settings.aws_profile)
    except LLMError as exc:
        print(f"Cannot start: {exc}")
        return 1
    command, args = default_screener_command()
    mcp = McpBridge(command, args, SCREENER_TOOLS)
    mcp.start()
    try:
        report = migrate(ws, symbols[0], llm, settings, mcp, backup="--no-backup" not in argv)
    finally:
        mcp.stop()
    print(report.text())
    return 0


def organise(argv: list[str]) -> int:
    """python -m app.cli organise SYMBOL [--no-backup]: file a company's loose documents into sources/<type>/."""
    from app.migrate import backup_workspace, organise_sources
    symbols = [a for a in argv if not a.startswith("--")]
    if len(symbols) != 1:
        print("usage: organise SYMBOL [--no-backup]")
        return 2
    ws = Workspace(get_settings().workspace)
    ws.ensure()
    report = organise_sources(ws, symbols[0]) if "--no-backup" in argv else None
    if report is None:
        backup = backup_workspace(ws)
        report = organise_sources(ws, symbols[0])
        report.backup = str(backup)
    print(report.text())
    for line in report.moved:
        print(f"  {line}")
    return 0
if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "migrate":
        sys.exit(migrate_stock(sys.argv[2:]))
    if cmd == "organise":
        sys.exit(organise(sys.argv[2:]))
    sys.exit({"init-workspace": init_workspace, "check-bedrock": check_bedrock}.get(cmd, lambda: print("usage: init-workspace | check-bedrock | migrate SYMBOL | organise SYMBOL") or 2)())
