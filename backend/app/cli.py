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


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    sys.exit({"init-workspace": init_workspace, "check-bedrock": check_bedrock}.get(cmd, lambda: print("usage: init-workspace | check-bedrock") or 2)())
