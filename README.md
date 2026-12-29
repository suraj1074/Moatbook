# Moatbook

**AI stock analysis for Indian equities, grounded in the documents.**

Moatbook is a private research desk for NSE/BSE-listed companies. Add a company and an AI analyst (Claude on Amazon Bedrock) reads its annual reports, concall transcripts, investor presentations and [Screener.in](https://www.screener.in) data. It answers your questions with citations that open the exact PDF page, and keeps a thesis and a tracking sheet for each company as plain Markdown files on your disk.

Everything runs on your machine. Only the text you chat about is sent to Bedrock.

![Chat on the left, the cited annual-report page on the right](docs/screenshots/workspace.png)

## What you get

Moatbook is a document-research tool, not a trading bot: it does no price prediction, signals or backtests. It helps you read, question and track the filings behind a company.

- **A first look in 2–3 minutes.** Add a company and the app pulls its financials from Screener, downloads the key documents from BSE/NSE, and writes a screening report: is it worth a deep dive, what has to be true, red flags, and data gaps.
- **Answers you can check.** Every claim cites `[file p.45]`. Click it and the PDF opens at that page.
- **Ask while you read.** Select text in any PDF or Markdown file, click *Ask AI*, and queue as many questions as you like. Send them together and each answer cites its passage.
- **A thesis and tracking sheet that you control.** The AI proposes changes in the chat. Nothing in `thesis.md` or `tracking.md` is rewritten until you say yes, and you then see a diff of what changed.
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

When you are ready, ask for a thesis and tracking-sheet draft. You review it in the chat before anything is written.

## Quick start

Clone the repo. You need [`uv`](https://docs.astral.sh/uv/), Node 18+, and AWS credentials that can call Claude on Amazon Bedrock.

```bash
make setup    # installs dependencies, creates .env and the workspace folder
make check    # optional: one tiny Bedrock call to confirm your access
make start    # builds the UI and serves the app at http://127.0.0.1:8000
```

Using a named AWS profile? Put `STOCKAI_AWS_PROFILE=my-profile` in `.env` (for SSO, run `aws sso login --profile my-profile` first). Otherwise the standard AWS credential chain is used. Credentials are checked before every chat message, so after renewing them you can just send again; no restart is needed.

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
4. **Update your thesis.** When something material changes, the AI offers once to reassess. You can also type `/reassess`. It shows its assessment in the chat and asks before writing anything.

| Shortcut | Does |
|---|---|
| `/first-look [focus]` | Screening report, for example `/first-look focus on cash conversion` |
| `/reassess` | Rethink thesis and tracking against new evidence |
| Ctrl/Cmd+K | Add company |
| Ctrl/Cmd+B | Hide or show the company list |

Other things worth knowing: each company keeps up to 8 document tabs and several separate chats; the button at the top right of the viewer hides the chat so wide tables fit; and a reply that hits the length limit continues by itself, with a *Continue* button if it still stops short.

## Your data

Research lives in `workspace/` (git-ignored; change it with `STOCKAI_WORKSPACE`). **Back it up: there is no undo for files the AI writes.**

```
workspace/stocks/<SYMBOL>/
  thesis.md        the thesis (kept under ~1,000 words), loaded into every chat
  tracking.md      key items by period, risks, recent developments, loaded into every chat
  financials/      screener.md (raw data, written by code), custom-ratios.md
  sources/         annual-reports/  concalls/  presentations/  announcements/  other/
  research/        first-look report, hypotheses, deep-dive notes
workspace/.chats/  saved conversations (hidden from the AI)
```

## Configuration

All settings are optional environment variables or `.env` entries (see `.env.example`). They keep the `STOCKAI_` prefix.

| Variable | Default | Purpose |
|---|---|---|
| `STOCKAI_AWS_PROFILE` | default chain | Named AWS profile |
| `STOCKAI_AWS_REGION` | boto3 default, then `us-west-2` | Bedrock region |
| `STOCKAI_DEFAULT_MODEL` | `sonnet` | `sonnet`, `haiku` or `opus` |
| `STOCKAI_SHOW_THINKING` | `true` | Stream the model's reasoning into the chat |
| `STOCKAI_WORKSPACE` | `./workspace` | Where your research is stored |
| `STOCKAI_PORT` | `8000` | Local port |
| `STOCKAI_MAX_UPLOAD_MB` | `300` | Upload size limit |
| `STOCKAI_SCREENER_ENABLED` | `true` | Screener/NSE data tools |
| `STOCKAI_MAX_DOWNLOADS_PER_TURN` | `5` | Documents the AI may download per message |

## Privacy and safety

- The app listens on `127.0.0.1` only and refuses to start on any other address. It has no login, so do not expose it.
- The AI can only touch files inside `workspace/`. It cannot edit `screener.md`, `sources/` or `archived_thesis/`, and it can download only HTTPS PDFs from bseindia.com, nseindia.com/.in and screener.in.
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
