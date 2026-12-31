# Moatbook

**AI stock analysis for Indian equities, grounded in the documents.**

Moatbook is a private research desk for NSE/BSE-listed companies. Add a company and an AI analyst (Claude on Amazon Bedrock) reads its annual reports, concall transcripts, investor presentations and [Screener.in](https://www.screener.in) data. It answers your questions with citations that open the exact PDF page, and keeps a thesis and a tracking sheet for each company as plain Markdown files on your disk.

Everything runs on your machine. Only the text you chat about is sent to Bedrock.

![Chat on the left, the cited annual-report page on the right](docs/screenshots/workspace.png)

## What you get

Moatbook is a document-research tool, not a trading bot: it does no price prediction, signals or backtests. It helps you read, question and track the filings behind a company.

- **A first look in 2–3 minutes.** Add a company and the app pulls its financials from Screener, downloads the key documents from BSE/NSE, and writes a screening report: can you make money in it over the next 1 to 3 years, what has to be true, red flags, and data gaps. It ends with the deep dives worth doing, for you to choose from.
- **Deep dives, one question at a time.** Pick a proposed deep dive (or ask your own). The AI gathers the evidence, answers with citations, writes a research note, and updates the hypotheses.
- **Answers you can check.** Every claim cites `[file p.45]`. Click it and the PDF opens at that page.
- **Ask while you read.** Select text in any PDF or Markdown file, click *Ask AI*, and queue as many questions as you like. Send them together and each answer cites its passage.
- **A thesis and tracking sheet that you control.** Once you have decided on a stock, the AI drafts them, and revisits them when something material changes. It proposes changes in the chat. Nothing in `thesis.md` or `tracking.md` is rewritten until you say yes, and you then see a diff of what changed.
- **You can see it work.** The model's reasoning streams in a *Thinking* panel, and each file it reads or writes appears as a step.

## From a company name to a thesis

**1. Add a company.** Search by name. Moatbook pulls the financials and key documents from Screener and BSE/NSE, then runs a first look.

<img src="docs/screenshots/add-company.png" alt="Adding a company" width="480">

**2. Read the first look.** In about three minutes it writes a screening report plus working files you can open and edit. Here is a loss-making company, where P/E and ROCE mean nothing, so the AI picks ratios that do: cash burn, operating loss per rupee of new sales, runway.

![Custom ratios chosen for this company](docs/screenshots/custom-ratios.png)

It also lists hypotheses, each with the evidence so far (cited to the page), what would disprove it, and how to test it.

![Hypotheses with evidence, disproof and a test](docs/screenshots/hypotheses.png)

**3. Ask about anything you read.** Select a passage, click *Ask AI*, and type your question. Queue several, send them together, and each answer cites the page it relied on.

![Asking a question about a selected passage](docs/screenshots/ask.png)

**4. Go deeper.** The first look ends with proposed deep dives. Pick one (`/deep-dive DD2`, or ask your own question) and the AI researches it, writes a note under `research/` and updates your hypotheses.

**5. Decide, then keep a thesis.** When you have decided to own or seriously consider the stock, ask for a thesis and tracking-sheet draft (`/reassess`). You review it in the chat before anything is written. From then on it is revisited whenever something material changes.

## Quick start

Clone the repo. You need [`uv`](https://docs.astral.sh/uv/), Node 18+, and AWS credentials that can call Claude on Amazon Bedrock.

```bash
make setup    # installs dependencies, creates .env and the workspace folder
make check    # optional: one tiny call to the default model to confirm your access
make start    # builds the UI and serves the app at http://127.0.0.1:8000
```

Using a named AWS profile? Put `MOATBOOK_AWS_PROFILE=my-profile` in `.env` (for SSO, run `aws sso login --profile my-profile` first). Otherwise the standard AWS credential chain is used. Credentials are checked before every chat message, so after renewing them you can just send again; no restart is needed.

The models are `global.anthropic.claude-sonnet-5-5` (default), Haiku 5.5 and Opus 5.5. Enable them in the Bedrock console for your account and region.

## Questions it answers well

- "Summarise the key risks in the latest annual report."
- "What did management say about margins on the last concall, and did they hit the earlier guidance?"
- "How has cash conversion trended over five years, and what drove the dip?"
- "Which of my thesis points does this quarter's result support or weaken?"

## Using it

1. **Add a company.** Click *Add company* (or press Ctrl/Cmd+K) and type a name such as "polycab". Leave *first-look analysis* on to start the report straight away.
2. **Add your own documents.** Drag a PDF onto the matching folder under `sources/` (for example `concalls/`). The AI downloads public filings itself, but anything it cannot reach is yours to add.
3. **Ask.** Type in the chat, or select text in a document and click *Ask AI*.
4. **Keep a thesis.** Type `/reassess` to draft one, or to rethink it after new evidence. When a thesis exists and something material changes (results, a risk, a price move), the AI offers once to reassess. It shows its assessment in the chat and asks before writing anything.

| Shortcut | Does |
|---|---|
| `/first-look [focus]` | Screening report, for example `/first-look focus on cash conversion` |
| `/deep-dive [question]` | Research one question in depth, for example `/deep-dive DD2` or `/deep-dive why did cash conversion dip` |
| `/reassess` | Draft or rethink the thesis and tracking against the evidence so far |
| Ctrl/Cmd+K | Add company |
| Ctrl/Cmd+B | Hide or show the company list |

Other things worth knowing: each company keeps up to 8 document tabs and several separate chats; the button at the top right of the viewer hides the chat so wide tables fit; and a reply that hits the length limit continues by itself, with a *Continue* button if it still stops short.

## Your data

Research lives in `workspace/` (git-ignored; change it with `MOATBOOK_WORKSPACE`). **Back it up: there is no undo for files the AI writes.**

```
workspace/stocks/<SYMBOL>/
  thesis.md        the thesis (kept under ~1,000 words), loaded into every chat
  tracking.md      key items by period, risks, recent developments, loaded into every chat
  financials/      screener.md (raw data, written by code), custom-ratios.md
  sources/         annual-reports/  concalls/  presentations/  announcements/  credit-ratings/  other/
  research/        first-look report, hypotheses, deep-dive notes
workspace/.chats/  saved conversations (hidden from the AI)
```

## Configuration

All settings are optional environment variables or `.env` entries (see `.env.example`).

| Variable | Default | Purpose |
|---|---|---|
| `MOATBOOK_AWS_PROFILE` | default chain | Named AWS profile |
| `MOATBOOK_AWS_REGION` | boto3 default, then `MOATBOOK_AWS_DEFAULT_REGION` (`us-west-2`) | Bedrock region |
| `MOATBOOK_DEFAULT_MODEL` | `sonnet` | `sonnet`, `haiku` or `opus` |
| `MOATBOOK_MODELS` | the three Claude models | Replace the model list (one line of JSON). Each model names its `provider` |
| `MOATBOOK_SHOW_THINKING` | `true` | Stream the model's reasoning into the chat |
| `MOATBOOK_THINKING_EFFORT` | model default | `low`, `medium`, `high`, ... how much the model thinks |
| `MOATBOOK_AWS_READ_TIMEOUT_S`, `MOATBOOK_AWS_MAX_ATTEMPTS` | `300`, `3` | How long and how often a Bedrock call is tried |
| `MOATBOOK_AWS_CHECK_TIMEOUT_S`, `MOATBOOK_AWS_CHECK_TTL_S` | `10`, `60` | The credential check: its timeout, and how long a pass is remembered |
| `MOATBOOK_WORKSPACE` | `./workspace` | Where your research is stored |
| `MOATBOOK_PORT` | `8000` | Local port |
| `MOATBOOK_MAX_UPLOAD_MB` | `300` | Upload size limit per file |
| `MOATBOOK_MAX_UPLOAD_FILES` | `1000` | Files accepted in one upload request |
| `MOATBOOK_MAX_CHAT_MB` | `8` | Size cap of one saved chat |
| `MOATBOOK_MAX_CHAT_TITLE_CHARS` | `80` | Longest chat title |
| `MOATBOOK_TIMEZONE` | `Asia/Kolkata` | Time zone of "today" as given to the model (an IANA name) |
| `MOATBOOK_MAX_AGENT_STEPS`, `MOATBOOK_MAX_OUTPUT_TOKENS`, `MOATBOOK_AGENT_MAX_CONTINUATIONS` | `40`, `16000`, `2` | Model calls allowed for one question, the longest single reply, and how often a cut-off reply is continued automatically |
| `MOATBOOK_AGENT_HISTORY_BUDGET_CHARS`, `MOATBOOK_AGENT_KEEP_RECENT_MESSAGES`, `MOATBOOK_AGENT_STUB_CHARS` | `350000`, `4`, `400` | When a long run is over the budget, older tool results are cut to the stub length and the newest messages stay whole |
| `MOATBOOK_CONTEXT_MAX_FILE_CHARS`, `MOATBOOK_CONTEXT_MAX_OPEN_FILE_CHARS`, `MOATBOOK_CONTEXT_MAX_LISTED_FILES` | `14000`, `20000`, `80` | What the model is given besides the conversation: the thesis and tracking, the open file, and the stock's file list |
| `MOATBOOK_CHAT_HISTORY_CHARS` | `120000` | Earlier messages kept in a chat; older ones are dropped first |
| `MOATBOOK_CHAT_MAX_MESSAGES`, `MOATBOOK_CHAT_MAX_MESSAGE_CHARS`, `MOATBOOK_CHAT_MAX_CHIPS`, `MOATBOOK_CHAT_MAX_CHIP_CHARS`, `MOATBOOK_CHAT_MAX_QUESTION_CHARS` | `200`, `200000`, `20`, `20000`, `4000` | Limits of one chat request |
| `MOATBOOK_TOOL_SUMMARY_CHARS` | `160` | Length of the one-line tool result shown in the chat |
| `MOATBOOK_TOOL_MAX_CHARS`, `MOATBOOK_TOOL_MAX_PDF_PAGES` | `40000`, `10` | Longest result, and most PDF pages, of one file-tool call |
| `MOATBOOK_TOOL_MAX_LIST_ENTRIES`, `MOATBOOK_TOOL_MAX_SEARCH_HITS`, `MOATBOOK_PDF_CACHE_SIZE` | `300`, `30`, `6` | Listing and search caps, and PDFs kept in memory |
| `MOATBOOK_SEARCH_BACKEND` | `keyword` | How the AI searches inside a document and across a company's files |
| `MOATBOOK_TOOL_SEARCH_HITS_PER_FILE`, `MOATBOOK_TOOL_MAX_SEARCH_FILES` | `3`, `40` | Matches shown per file, and files searched, by one search across a company |
| `MOATBOOK_RATIO_DEFAULT_PERIODS`, `MOATBOOK_RATIO_MAX_PERIODS`, `MOATBOOK_RATIO_MAX_ITEMS` | `3`, `10`, `20` | The ratio calculator: periods computed by default, the most periods, the most ratios per call |
| `MOATBOOK_DOWNLOAD_ALLOWED_HOSTS` | BSE, NSE, Screener | JSON list of the only hosts documents may be downloaded from |
| `MOATBOOK_MAX_DOWNLOAD_MB`, `MOATBOOK_DOWNLOAD_MAX_REDIRECTS`, `MOATBOOK_DOWNLOAD_TOTAL_TIMEOUT_S` | `150`, `4`, `150` | Download size, redirect and time limits |
| `MOATBOOK_DATA_CALL_TIMEOUT_S`, `MOATBOOK_COMPANY_SEARCH_TIMEOUT_S`, `MOATBOOK_REFRESH_TIMEOUT_S` | `90`, `20`, `60` | Time allowed for a data call, the company search, and each call while refreshing `screener.md` |
| `MOATBOOK_SCREENER_ANNUAL_YEARS` | `10` | Years of annual statements written to `screener.md` |
| `MOATBOOK_TOOL_DEFAULT_PDF_PAGES`, `MOATBOOK_TOOL_DEFAULT_SEARCH_HITS`, `MOATBOOK_TOOL_MAX_FILE_MB` | `5`, `15`, `5` | Pages and matches returned when the AI gives no limit, and the largest text file it may read |
| `MOATBOOK_EDIT_MAX_FILE_CHARS`, `MOATBOOK_EDIT_MAX_DIFF_LINES` | `200000`, `300` | Longest document the AI may write, and longest diff shown |
| `MOATBOOK_SCREENER_ENABLED` | `true` | Screener/NSE data tools |
| company search cache and result limits, download timeouts, data-service restart settings | see `.env.example` | Rarely worth changing |
| `MOATBOOK_MAX_DOWNLOADS_PER_TURN` | `5` | Documents the AI may download per message |

## Privacy and safety

- The app listens on `127.0.0.1` only and refuses to start on any other address. It has no login, so do not expose it.
- The AI can only touch files inside `workspace/`. It can write only `thesis.md` (always rewritten whole), `tracking.md` (edited row by row), `financials/custom-ratios.md` (written by the ratio calculator from the AI's formulas) and files under `research/` (its rough-work folder), and it can download only HTTPS PDFs from bseindia.com, nseindia.com/.in and screener.in.
- "Ask me before rewriting the thesis" is an instruction to the model, not something the code enforces. Read the assessment before you say yes.
- Company data comes from the open-source [screener-mcp](https://github.com/LogeshR15/screener-mcp), which scrapes Screener.in and NSE. It can break when those sites change. Keep use light and personal.

## Limits

- Scanned PDFs have no text layer, so selection and search do not work on them. There is no OCR.
- Figures the AI reads from call transcripts can be approximate ("~17%"). The Screener file is exact.
- It has no live prices. It works from your workspace and the data tools.
- Moatbook is a screening aid for your own research. It is not investment advice, and it is not a SEBI-registered adviser or research analyst.

## For contributors

`make dev` runs the backend and the UI with hot reload (UI at http://127.0.0.1:5173). `make test` runs the backend tests and the frontend type check and tests. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for how the code is organised and where to change things.

## License

[MIT](LICENSE)
