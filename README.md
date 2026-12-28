# Stock Analysis Workspace

A local, AI-assisted workspace for fundamental analysis of Indian stocks. Companies and their files on the left, a research chat in the
middle, the selected document on the right. Select text in a document, send it to the chat, and ask. Answers cite the file and page, and every
citation is a link.

```
┌─ Companies ───┬─ Chat (Claude) ───────────────┬─ Document ────────────┐
│ ▾ HDFCBANK    │ quoted passages + questions   │ tracking.md / AR.pdf  │
│   thesis.md   │ answer with [file p.N] links  │ select text → Ask AI  │
│   tracking.md │ tool steps (what it read)     │ (PDF text selection   │
│   financials/ │ diffs of files it wrote       │  works, with pages)   │
│   sources/    │                               │                       │
│   research/   │                               │                       │
└───────────────┴───────────────────────────────┴───────────────────────┘
```

## Quick start

Needs: `uv`, Node 18+/20, and AWS credentials with Bedrock access to Claude (the default credential chain is used).

```bash
make setup    # installs dependencies, creates ./workspace
make check    # optional: one tiny Bedrock call to verify access
make start    # builds the UI and serves it at http://127.0.0.1:8000
```

For development with hot reload: `make dev` (UI on http://127.0.0.1:5173). Tests: `make test`.
To use a named AWS profile, set `STOCKAI_AWS_PROFILE=<profile>` in `.env` (for SSO profiles, run `aws sso login --profile <profile>` first).
Without it, the default credential chain is used (including the `AWS_PROFILE` environment variable).
Credentials are verified (`sts:GetCallerIdentity`) before each chat request. If they are missing or expired, the chat tells you to update them; refresh and send again, no restart is needed.

## Adding a company

Click **Add company** (or press Ctrl/Cmd+K) and type a name such as "polycab". Search uses Screener, so you do not need the exact NSE symbol;
if search is offline you can type the symbol by hand. Companies already in your workspace are marked as added. The dialog has a switch for the
first-look analysis (on by default, remembered between uses).

## Your data: `workspace/`

Created by `make setup` (and on first start if missing). It is git-ignored, so your research is never committed.
Change the location with `STOCKAI_WORKSPACE` in `.env`. **Back it up: there is no undo for files the AI writes.**

```
workspace/stocks/<SYMBOL>/
  thesis.md            short thesis. Loaded into every chat.
  tracking.md          key items over time, risks, recent developments. Loaded into every chat.
  financials/
    screener.md        raw Screener data in Screener's layout, written by the app
    custom-ratios.md   ratios that suit this company, written by the AI
  sources/             original documents, filed by type
    annual-reports/  concalls/  presentations/  announcements/  other/
  research/            rough work: first look, hypotheses, deep-dive agenda, deep-dive notes
  archived_thesis/     older thesis versions (created only when a new version starts)
```

| File | What it holds |
|---|---|
| `thesis.md` | Thesis, why it could work, what could go wrong, valuation view, what would change my mind, and a dated change log. Aim: 1,000 words or less. |
| `tracking.md` | **Key items to track**: one row per item, with its last four periods under real headers (Q3FY26 ... Q2FY27, FY23 ... FY26), a watch level and a read (✓ on track, ⚠ watch, ✗ off track). Items are grouped by cadence (quarterly, annual, and others where needed). **Risks** and **Recent developments** (newest first). Aim: 12 key items, 8 risks, 8 developments. |
| `financials/screener.md` | Top ratios, 8 quarters, 10 years of P&L, balance sheet, cash flows, ratios, shareholding and peers, with Screener's own row labels. Written by code from the data tools; the AI never retypes the numbers. Rows the tool computes itself (growth, free cash flow) are left out and belong in `custom-ratios.md`. |
| `research/` | `first-look-<date>.md`, `hypotheses.md`, `deep-dives.md`. Nothing here reaches thesis or tracking unless you approve it. |

**Adding documents:** drag a file onto the `sources/` subfolder it belongs in (for example `concalls/`), or copy it there on disk and refresh. Files dropped on a company or on `sources/` itself land in `sources/other/`; the app does not guess the type from the file name, so move them yourself if you want them filed. Documents the AI downloads are filed by type automatically.
Supported: PDF, MD, TXT, CSV, JSON (readable by the AI) and XLSX, XLS, DOCX, PPTX, HTML (stored only).

## First-look analysis

Adding a company starts `/first-look` in the chat unless you switch it off in the dialog. For an existing company click **Run first-look
analysis** in its empty chat, or type `/first-look` (add words after it to steer it, for example `/first-look focus on cash conversion`).
It takes about 2 to 3 minutes. It downloads up to 5 documents into `sources/`, writes `financials/screener.md` and `financials/custom-ratios.md`,
and writes `research/first-look-<date>.md` (screening view: worth a deep dive yes / maybe / no / not enough data, scorecard, what has to be true,
what the price implies, red flags, data gaps), `research/hypotheses.md` and `research/deep-dives.md`. It does not touch thesis or tracking; it
ends by offering to draft them, which you approve in the chat first.

It is a screening view for your own research, not investment advice. If a data tool or a download fails it says so in the report.

## How the thesis and tracking change

`thesis.md` and `tracking.md` drive decisions, so they are only rewritten as two whole documents, and only after you say yes:

1. When something relevant happens (a first look finishes, a number crosses a watch level, a trigger may be hit, a material development) the AI
   offers once, in one line, to reassess. You can also type `/reassess`.
2. If you agree, it thinks the whole thing through and shows its assessment **in the chat**: what changed, what might be off in the thesis,
   whether it holds, needs adjusting or may have changed, and the exact changes it would make (new wording per thesis section, every key item, risk
   and development row that changes or merges).
3. It asks "Shall I apply this?" and stops. After your yes it writes both complete documents, and the chat shows the diff of what was written.
   A new thesis version first copies the old one into `archived_thesis/`.

**This is a rule in the prompt, not something the code enforces**, so read the assessment before you say yes. After "yes" the AI rebuilds the
documents from the chat, so the written text can differ slightly from what it showed; the diff afterwards is your check.

## Using the chat and the viewer

- **Tabs:** every file you open (including chat citations) gets a tab above the viewer. Each company has its own tabs, remembered between sessions, up to 8 (the least recently used closes when you open a ninth). A tab remembers its page, zoom and scroll position. Close one with its x or a middle-click. Files the AI writes open in a background tab, so your reading place is not taken away.
- **Ask AI:** select text in a markdown or PDF document, click *Ask AI* and type your question about that passage. It goes onto a list under the document
  (with a cross to cancel any of them). Keep reading and add more, then press **Send N questions** to give the AI all of them in one message. Each answer
  is headed by its question and cites the passage. The list can span several documents of the same company.
- **Sidebar:** the button next to refresh (or Ctrl/Cmd+B) hides the company list; the same shortcut, or the button at the left of the chat header, brings it back.
- **Citations:** `[stocks/X/sources/annual-reports/file.pdf p.45]` opens that PDF at the page; a list like `p.5,9` gives one link per page.
- **Widen:** the button at the top right of the document hides the chat, so wide tables (key items) fit.
- **Models:** Claude Sonnet 5.5 by default; Haiku 5.5 (fast) and Opus 5.5 (deep) in the dropdown. IDs are in `backend/app/config.py`.
- **Commands:** `/first-look` and `/reassess`. Any markdown file you add to `backend/app/playbooks/` becomes a `/command` named after the file.
- **Several chats per company.** The title at the top of the chat opens a list of that company's chats. Start a new one with **+**, reopen an old one and
  carry on, rename or delete it. Chats are isolated from each other; anything worth keeping belongs in `thesis.md`, `tracking.md` or `research/`.
- **Where chats are stored:** hidden files in `workspace/.chats/<SYMBOL>/`. They are not shown in the file tree, the AI cannot read them, and they are
  included in workspace backups. Chats that older versions kept in the browser are copied in once, as "Earlier conversation".
- **Long answers.** If a reply hits the output limit the app continues it twice by itself. If it is still cut off, press **Continue** under the message,
  or ask for a shorter version. Very long chats send only the most recent messages (about 120,000 characters) to the model.

## The prompt is a set of files

`backend/app/prompts/system.md` is always loaded (role, tools, citation and market rules, the approval rule for the core documents). The detailed
instructions are separate files the AI loads only when it needs them, through `load_instructions`: `backend/app/prompts/topics/core-docs.md`
(thesis and tracking formats, the real-period tables, merging rows instead of adding duplicates) and `backend/app/playbooks/*.md`
(`first-look`, `reassess`). Edit them like any text file; changes apply to the next message. Names starting with an underscore are internal.

## Data tools and downloads

The backend starts the open-source [screener-mcp](https://github.com/LogeshR15/screener-mcp) server (public mode, no login) and offers 17 of its tools
to the AI. Its portfolio, notebook and document-RAG tools stay off. The status shows at the bottom of the left panel. Set
`STOCKAI_SCREENER_ENABLED=false` to turn it off. It scrapes Screener.in and NSE, so it can break when those sites change (the peer-comparison
section is the usual casualty; the file says so when a section could not be refreshed); keep use light and personal.

Downloads go to the matching `sources/` subfolder (at most 5 per message) and only accept https links on bseindia.com, nseindia.com/.in and screener.in that a data tool
returned or you pasted; every redirect is re-checked. When a download fails the AI says which document to upload.

## What the code enforces and what the prompt asks

- **Code:** all file access stays inside `workspace/`; `screener.md`, `sources/` and `archived_thesis/` cannot be edited by the AI; writing needs
  non-empty content; the download allow-list above; the loopback-only server.
- **Prompt (and so only as reliable as the model):** asking you before rewriting thesis and tracking, their formats and size, merging rows instead of
  adding duplicates, one-line soft offers, and citation format.

## Security model

There is no login, so the app only listens on `127.0.0.1` and refuses to start otherwise. Requests must carry a local `Host` (blocks DNS rebinding)
and no foreign `Origin` (blocks other websites in your browser from calling it). File access is confined to `workspace/`: no `..`, absolute paths,
hidden files or symlinks that point outside. Uploads are restricted by type and size, and non-PDF/text files are never served inline.
Your documents are sent to Amazon Bedrock when you chat about them.

## Configuration (`.env`, all optional)

`STOCKAI_AWS_PROFILE`, `STOCKAI_AWS_REGION`, `STOCKAI_DEFAULT_MODEL`, `STOCKAI_WORKSPACE`, `STOCKAI_PORT`, `STOCKAI_MAX_UPLOAD_MB`, `STOCKAI_SCREENER_ENABLED`,
`STOCKAI_MAX_DOWNLOADS_PER_TURN`. Credentials are never stored here; the normal AWS credential chain is used.

## Upgrading a company from the older layout

Companies created before the current layout had `calls/`, `filings/`, `presentations/`, `risks.md` and so on. To convert one:

```bash
cd backend && uv run python -m app.cli migrate SYMBOL        # add --no-backup or --no-ai if you want
```

It copies the whole workspace to `workspace.backup-<time>/` first, moves documents into `sources/` and notes into `research/`, rewrites the cited paths
so links keep working, regenerates `financials/screener.md`, and has Claude write the new `thesis.md` and `tracking.md` from the old notes (it writes
without asking, since running the command is your approval). Read the result afterwards; the new thesis is a draft built from the old notes.

A company that is already in the current layout but has documents loose in `sources/` can be filed into the type folders with:
```bash
cd backend && uv run python -m app.cli organise SYMBOL       # backs up the workspace first; --no-backup to skip
```
It sorts by the tag in the file name (`AR`, `concall`, `presentation`, `announcement`, which the app's own downloads carry), puts anything else in
`sources/other/`, and rewrites the cited paths in the company's markdown files and saved chats. `migrate` does the same sorting.

## Project layout

```
backend/    FastAPI app: workspace sandbox, agent loop, Bedrock client, tools, prompts   (uv)
  app/prompts/    system.md and topics/*.md
  app/playbooks/  /commands (also loadable by the AI)
frontend/   React + Vite + TypeScript UI                                                (npm)
workspace/  your files (created by setup, not committed)
```

## Known limits

- Scanned PDFs have no text layer, so selection and search do not work on them; there is no OCR.
- Figures the AI takes from call transcripts can be approximate ("~17%"); the Screener file is exact.
- The AI works from what is in the workspace and the data tools; it has no live prices.
