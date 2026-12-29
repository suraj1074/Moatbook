"""Small helpers run by the Makefile: `python -m app.cli init-workspace`."""
from __future__ import annotations

import sys

from app.config import get_settings
from app.workspace import Workspace


def init_workspace() -> int:
    root = Workspace(get_settings().workspace).ensure()
    print(f"Workspace ready: {root}")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    sys.exit({"init-workspace": init_workspace}.get(cmd, lambda: print("usage: init-workspace") or 2)())
