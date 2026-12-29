"""Small helpers run by the Makefile: `python -m app.cli init-workspace | check-model [MODEL_KEY]`."""
from __future__ import annotations

import sys

from app.config import get_settings
from app.llm import LLMError, make_llm
from app.workspace import Workspace


def init_workspace() -> int:
    root = Workspace(get_settings().workspace).ensure()
    print(f"Workspace ready: {root}")
    return 0


def check_model(model_key: str | None = None) -> int:
    """One tiny call to the chosen model (the default one if none is named) to confirm access works."""
    settings = get_settings()
    key = model_key or settings.default_model
    try:
        llm = make_llm(settings, key)
        spec = settings.models[key]
        text = ""
        for ev in llm.stream(
            spec.id, [{"text": "Reply with the single word: ok"}], [{"role": "user", "content": [{"text": "ping"}]}], [], 20
        ):
            if ev["type"] == "text_delta":
                text += ev["text"]
    except LLMError as exc:
        print(f"Model check failed: {exc}")
        return 1
    print(f"OK: {spec.label} ({spec.provider}, {spec.id}) replied {text.strip()!r}")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "check-model":
        sys.exit(check_model(sys.argv[2] if len(sys.argv) > 2 else None))
    if cmd == "init-workspace":
        sys.exit(init_workspace())
    print("usage: init-workspace | check-model [MODEL_KEY]")
    sys.exit(2)
