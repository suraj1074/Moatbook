"""Application settings. Override any value with an MOATBOOK_* environment variable or .env."""
from __future__ import annotations

from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]

# IPv6 ([::1]) is left out on purpose: Starlette's host check cannot parse bracketed addresses.
LOOPBACK_HOSTS = {"127.0.0.1", "localhost"}


class ModelSpec(BaseModel):
    label: str
    # The provider's own model id (for Bedrock, the model or inference-profile id).
    id: str
    # Which entry of app.llm.factory.PROVIDERS serves this model.
    provider: str = "bedrock"


DEFAULT_MODELS: dict[str, ModelSpec] = {
    "sonnet": ModelSpec(provider="bedrock", label="Claude Sonnet 5.5", id="global.anthropic.claude-sonnet-5-5"),
    "haiku": ModelSpec(provider="bedrock", label="Claude Haiku 5.5 (fast)", id="global.anthropic.claude-haiku-5-5"),
    "opus": ModelSpec(provider="bedrock", label="Claude Opus 5.5 (deep analysis)", id="global.anthropic.claude-opus-5-5"),
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MOATBOOK_",
        env_file=str(REPO_ROOT / ".env"),
        extra="ignore",
    )

    # The app has no login, so it only ever listens on loopback (see main.py).
    host: str = "127.0.0.1"
    port: int = 8000
    # Port of the Vite dev server; its origin is accepted during `make dev`.
    dev_port: int = 5173

    workspace: Path = REPO_ROOT / "workspace"
    frontend_dist: Path = REPO_ROOT / "frontend" / "dist"

    # None -> boto3's normal resolution (AWS_REGION, ~/.aws/config), then us-west-2.
    aws_region: str | None = None
    # Named profile from ~/.aws/config or ~/.aws/credentials. None -> the default credential chain.
    aws_profile: str | None = None
    # Used when neither aws_region nor the AWS configuration names a region.
    aws_default_region: str = "us-west-2"
    # Seconds to wait for Bedrock to send the next part of a reply, and how many times a call is tried.
    aws_read_timeout_s: int = 300
    aws_max_attempts: int = 3
    # The check that credentials work (before a request) waits at most this long, and is not repeated
    # for this many seconds after it passed.
    aws_check_timeout_s: int = 10
    aws_check_ttl_s: int = 60
    # The models offered in the UI. Replace or extend with MOATBOOK_MODELS (one line of JSON in .env).
    models: dict[str, ModelSpec] = DEFAULT_MODELS
    default_model: str = "sonnet"

    # The time zone of "today" as the model sees it (an IANA name). Indian markets: IST.
    timezone: str = "Asia/Kolkata"
    max_agent_steps: int = 40
    max_output_tokens: int = 16000
    # A reply cut off by the output limit is continued up to this many times before the user is asked to press Continue.
    agent_max_continuations: int = 2
    # Long tool-heavy runs: once the conversation passes this many characters (about 90k tokens), the oldest tool
    # results are replaced by their first `agent_stub_chars` characters. The newest `agent_keep_recent_messages` stay whole.
    agent_history_budget_chars: int = 350_000
    agent_keep_recent_messages: int = 4
    agent_stub_chars: int = 400
    # The one-line summary of a tool result shown in the chat.
    tool_summary_chars: int = 160
    # What the model is given besides the conversation: the thesis and tracking files, the open file, and the file
    # list of the stock. Earlier messages are dropped, oldest first, beyond `chat_history_chars` (about 30k tokens).
    context_max_file_chars: int = 14_000
    context_max_open_file_chars: int = 20_000
    context_max_listed_files: int = 80
    chat_history_chars: int = 120_000
    # The most one chat request may carry. It stops a runaway client; ordinary use is far below it.
    chat_max_messages: int = 200
    chat_max_message_chars: int = 200_000
    chat_max_chips: int = 20            # passages quoted from documents in one message
    chat_max_chip_chars: int = 20_000   # one quoted passage
    chat_max_question_chars: int = 4_000  # the question attached to a quoted passage
    # Ask Claude for a summary of its reasoning and stream it to the chat while it works.
    show_thinking: bool = True
    # How much the model thinks: low, medium, high, ... None leaves it to the model's own default.
    thinking_effort: str | None = None
    max_upload_mb: int = 300
    # Files accepted in one upload request. High on purpose: it only stops a runaway request.
    max_upload_files: int = 1000
    # Saved chats: size cap of one chat file, and how long a chat title may be.
    max_chat_mb: int = 8
    max_chat_title_chars: int = 80
    # What the model's file tools return and write. These keep one tool result, and one document, within what
    # the model can usefully read in a single step.
    tool_max_chars: int = 40_000          # longest result of one tool call; more is cut with a note
    tool_max_pdf_pages: int = 10          # most PDF pages one read_file call returns
    tool_max_list_entries: int = 300      # most files or folders one list_files call returns
    tool_max_search_hits: int = 30        # most matches one search_in_file call returns
    tool_default_pdf_pages: int = 5       # pages read when the model gives no end page
    tool_default_search_hits: int = 15    # matches returned when the model gives no limit
    tool_max_file_mb: int = 5             # largest text file the model may read or search
    tool_search_hits_per_file: int = 3    # matches shown per file by search_documents
    tool_max_search_files: int = 40       # most files one search_documents call searches
    # How search_in_file finds matches. "keyword" is the only backend today; see agent/tools/search/backends.py.
    search_backend: str = "keyword"
    # The ratio calculator.
    ratio_default_periods: int = 3        # latest periods computed when the model does not say
    ratio_max_periods: int = 10
    ratio_max_items: int = 20             # most ratios in one call
    ratio_max_formula_chars: int = 300
    pdf_cache_size: int = 6               # PDFs whose text is kept in memory, so repeat reads are instant
    edit_max_file_chars: int = 200_000    # longest document the model may write
    edit_max_diff_lines: int = 300        # longest diff shown to the user after a write

    # Screener.in / NSE data tools (run as a local MCP server) and the document downloader.
    screener_enabled: bool = True
    max_downloads_per_turn: int = 5
    max_download_mb: int = 150
    # How documents are downloaded. Only these hosts (and their subdomains) are ever contacted.
    download_allowed_hosts: list[str] = [
        "bseindia.com", "nseindia.com", "nseindia.in", "screener.in",
        # credit rating agencies: their rationales may be PDFs or web pages
        "crisilratings.com", "crisil.com", "icra.in", "careratings.com", "careedge.in",
        "indiaratings.co.in", "acuite.in", "brickworkratings.com", "infomerics.com",
    ]
    download_max_redirects: int = 4
    download_total_timeout_s: int = 150     # the whole download, from first byte requested to last byte saved
    download_connect_timeout_s: int = 10
    download_read_timeout_s: int = 60       # how long to wait for the next piece of the file
    download_user_agent: str = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )
    # The data service (screener-mcp) and what is built from it.
    data_call_timeout_s: int = 90           # one call to the data service
    company_search_timeout_s: int = 20      # the company search in the add-company dialog
    refresh_timeout_s: int = 60             # each call made while refreshing screener.md
    mcp_startup_wait_s: int = 20            # how long a chat waits for the data service to be ready
    mcp_restart_cooldown_s: int = 30        # least time between restarts of a data service that died
    mcp_description_chars: int = 1200       # longest tool description passed on to the model
    screener_annual_years: int = 10         # years of annual statements written to screener.md
    company_search_cache_size: int = 200    # recent company searches kept, so typing does not repeat calls
    company_search_max_results: int = 8
    peers_max: int = 5                      # most peers added to one company (a cap, not a target: fewer is fine)

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Unknown time zone '{value}'. Use an IANA name such as Asia/Kolkata.") from exc
        return value

    @property
    def allowed_hosts(self) -> list[str]:
        return ["127.0.0.1", "localhost"]

    @property
    def allowed_origins(self) -> set[str]:
        ports = {self.port, self.dev_port}
        return {f"http://{h}:{p}" for h in ("127.0.0.1", "localhost") for p in ports}


def get_settings() -> Settings:
    return Settings()
