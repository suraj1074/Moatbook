"""The search backends on offer. To add one: write its module here, add one line below, then select it with
MOATBOOK_SEARCH_BACKEND. The `search_in_file` and `search_documents` tools, their descriptions and the prompts stay as they are."""
from __future__ import annotations

from collections.abc import Callable

from app.agent.tools.base import ToolError
from app.agent.tools.search.base import SearchBackend
from app.agent.tools.search.keyword import KeywordSearch
from app.config import Settings

BACKENDS: dict[str, Callable[[Settings], SearchBackend]] = {
    "keyword": KeywordSearch,
}


def make_backend(settings: Settings) -> SearchBackend:
    builder = BACKENDS.get(settings.search_backend)
    if builder is None:
        raise ToolError(f"Unknown search backend '{settings.search_backend}'. Available: {', '.join(sorted(BACKENDS))}.")
    return builder(settings)
