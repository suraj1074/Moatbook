# Moatbook architecture

How the code is organised, what each file does, and how a chat message travels through it.

## Overview

```
┌──────────── Browser (React + Vite) ───────────┐        ┌────────────── Backend (FastAPI) ──────────────┐
│ Explorer │ ChatPanel │ Viewer (PDF / Markdown) │  HTTP  │ api.py ── workspace.py ── files on disk       │
│  file    │  chat,    │  tabs, Ask AI,          │ ─────► │   │                                           │
│  tree    │  steps,   │  question tray          │  SSE   │   └── agent/loop.py ──► llm/bedrock.py ──► AWS│
└───────────────────────────────────────────────┘ ◄───── │            │                                  │
                                                         │            ├── agent/tools.py   (read files)  │
                                                         │            ├── agent/registry.py (all tools)  │
                                                         │            ├── edits.py         (write files) │
                                                         │            ├── downloader.py    (BSE/NSE PDFs)│
                                                         │            └── mcp_bridge.py ──► screener-mcp │
                                                         └───────────────────────────────────────────────┘
                                                                          workspace/   (plain files)
```

- The **workspace** is a folder of plain files. It is the only state the app keeps, apart from small UI preferences in the browser's `localStorage` (open tabs, active company, model, panel sizes).
- The **backend** is a single FastAPI process. It serves the built frontend, the file and chat APIs, and one streaming endpoint (`POST /api/chat`) that runs the AI agent.
- The **agent** is a loop: send the conversation to Claude on Amazon Bedrock, run any tools Claude asks for, send the results back, and repeat until Claude answers. Events stream to the browser as server-sent events.
- **Prompts are Markdown files**, not code, so behaviour can be changed without touching Python.

## One chat message, end to end

1. `ChatPanel.tsx` posts the last 30 messages, the active company and the open file to `POST /api/chat` (`api.ts: streamChat`).
2. `api.py` creates a Bedrock client (this checks AWS credentials with `sts:GetCallerIdentity` first) and calls `run_agent`.
3. `agent/context.py` builds the messages: it expands a leading `/command` into its playbook, drops the oldest messages beyond ~120k characters, and prepends a `<context>` block to the newest one. That block holds today's date, the company's file list, `thesis.md`, `tracking.md` and the open file.
4. `agent/loop.py` calls Bedrock (`llm/bedrock.py`) and streams the result. Each model step can produce:
   - **thinking**: a summary of the model's reasoning, sent as `thinking_delta` events;
   - **text**: the answer, sent as `text_delta` events;
   - **tool calls**: run through `agent/registry.py`, reported as `tool_start` / `tool_end`, with results fed back into the next step. A file write also yields `file_edited` (with a diff) and `files_changed`.
5. The loop stops when the model answers without a tool call, after 40 steps, or on an error. It ends with a `usage` event (tokens in, out, cached).
6. The browser appends the events to the assistant message and saves the finished chat through `PUT /api/chats/...`.

Details that matter when changing the loop:

- **Prompt caching.** The system prompt, the tool list and the end of the conversation carry cache points, so each step re-reads only what is new.
- **Long runs.** When the conversation passes ~350k characters, old tool results are replaced with short stubs (`shrink_history`).
- **Cut-off replies.** If a reply hits the output limit mid-text, the loop asks the model to continue, up to twice. A reply that stops while still thinking has nothing to continue from and ends with an error and a *Continue* button.
- **Thinking.** `llm/bedrock.py` requests `thinking: {type: adaptive, display: summarized}` (turn off with `STOCKAI_SHOW_THINKING=false`). Without `display: summarized`, Claude 5 models still think but return the text empty, which is why the chat used to look idle. Reasoning blocks keep their signature and are sent back unchanged with tool results, as Claude requires.

## Backend (`backend/app/`)

| File | What it does |
|---|---|
| `main.py` | App factory and entry point. Wires settings, workspace, Bedrock, the Screener bridge and the security middleware. Refuses to bind to anything but loopback. |
| `config.py` | `Settings` (all `STOCKAI_*` variables) and the model list (`sonnet`, `haiku`, `opus`). |
| `api.py` | All HTTP routes: file tree, text/raw/upload, companies search and create, chats, commands, health, and the streaming `/chat`. |
| `security.py` | `LocalGuard` middleware: rejects requests with a foreign `Origin` and sets a restrictive CSP. Works with `TrustedHostMiddleware` (in `main.py`), which blocks DNS rebinding. |
| `schemas.py` | Pydantic request models for chat, chats and stocks. |
| `workspace.py` | The sandbox. Every path from the browser or the model goes through `Workspace.resolve` (no `..`, absolute paths, hidden files or symlinks out of the root). Also builds the tree, creates companies from templates, and saves uploads. |
| `chats.py` | Saved chats: one JSON file per chat in `workspace/.chats/<SYMBOL>/`. |
| `edits.py` | Writes on the model's behalf: exact-text edits, whole-file writes with a diff, atomic saves, and `archive_thesis`. Protects `screener.md`, `sources/` and `archived_thesis/`. |
| `financials.py` | Builds `financials/screener.md` from Screener data. Code writes the numbers so the model cannot mistype them. |
| `downloader.py` | Fetches PDFs from BSE/NSE/Screener. HTTPS only, host allow-list, every redirect re-checked, public IPs only, size and time limits. |
| `mcp_bridge.py` | Runs the `screener-mcp` server as a subprocess and exposes its tools to the synchronous agent loop through a background event loop. Restarts it after a crash. |
| `cli.py` | `init-workspace` and `check-bedrock`, used by the Makefile. |

### `agent/`

| File | What it does |
|---|---|
| `loop.py` | The agent loop described above. |
| `context.py` | Turns a chat request into Bedrock messages: history cleanup and trimming, quoted passages (`<quote>` blocks), and the `<context>` block. |
| `registry.py` | `ToolSession`: the full tool list for one turn, and dispatch. Also holds which Screener tools are offered (17 of them; portfolio, notebook and document-RAG tools stay off). |
| `tools.py` | The read-only tools: `list_files`, `read_file`, `read_pdf_pages`, `search_in_file`, with a small PDF text cache. |
| `prompts.py` | Assembles the system prompt and serves `load_instructions` topics. |
| `commands.py` | Slash commands: `/name` is replaced by `playbooks/name.md`. |

### `llm/bedrock.py`

A streaming client on the Bedrock Converse API. It turns the event stream into `text_delta`, `thinking_delta`, `tool_progress` (a large tool call is still being written) and a final `message`. It also verifies credentials before each request and translates AWS errors into messages a user can act on. The `LLM` protocol lets tests swap in a fake.

### Prompts (`prompts/` and `playbooks/`)

| File | Role |
|---|---|
| `prompts/system.md` | Always loaded: role, how to work, citation format, Indian market conventions, tools, and the approval rule for the core documents. |
| `prompts/topics/core-docs.md` | Loaded on demand: the formats of `thesis.md` and `tracking.md`. |
| `playbooks/first-look.md` | The `/first-look` procedure. |
| `playbooks/reassess.md` | The `/reassess` procedure. |

Add a Markdown file to `playbooks/` and it becomes a `/command` named after the file. The first line may be `<!-- description: ... -->` to set its description. Files starting with `_` are loadable by the model but not offered as commands.

## Frontend (`frontend/src/`)

| File | What it does |
|---|---|
| `main.tsx`, `App.tsx` | Entry point and layout: three resizable panels, the open tabs per company, and the shared state that connects them (batched questions, auto-start of a first look, refresh after the AI writes a file). |
| `api.ts` | Typed `fetch` wrappers, and `streamChat`, which parses the server-sent events. |
| `types.ts` | Shared types, including the `ChatEvent` union that mirrors what the backend streams. |
| `styles.css` | All styling (CSS variables for the theme). |

`components/`

| File | What it does |
|---|---|
| `Explorer.tsx` | Company list and file tree. Drag-and-drop upload, refresh, collapse. |
| `AddCompanyDialog.tsx` | Search by company name (via Screener) and create a company, with the first-look switch. |
| `ChatPanel.tsx` | The chat: messages per chat kept in memory so a reply keeps streaming when you switch chats, saving, new chat, batch sending, stop. |
| `ChatParts.tsx` | Tool-step chips, the *Thinking* panel, and the "working" status bar with its timer. |
| `ChatSwitcher.tsx` | The dropdown to open, rename and delete a company's chats. |
| `Viewer.tsx` | Tabbed document area. Renders Markdown, lets you select text and ask about it. |
| `PdfViewer.tsx` | pdf.js viewer with page jump, zoom and text selection (lazy-loaded). |
| `QuestionTray.tsx` | The list of questions you collect while reading, sent together. |
| `EditCard.tsx`, `Diff.tsx` | A record of a file the AI wrote, with its diff. |
| `Markdown.tsx` | Markdown rendering. Turns `[file p.N]` citations into links that open the file. |
| `Avatar.tsx` | Coloured initials for a company. |

`lib/` (pure functions, unit-tested)

| File | What it does |
|---|---|
| `cite.ts` | Finds `[stocks/... p.5,9]` citations and turns them into links. |
| `tabs.ts` | Tab sets per company: open, activate, close, least-recently-used eviction, persistence. |
| `lines.ts` | Maps selected text back to source line numbers; file-kind helpers. |
| `chatTitle.ts` | Chat titles and short dates. |
| `avatar.ts` | Stable colour per symbol. |

## Data on disk

```
workspace/
  README.md                   short note for anyone browsing the folder
  .chats/<SYMBOL>/<id>.json   saved chats (hidden: not in the tree, not readable by the AI)
  stocks/<SYMBOL>/
    thesis.md  tracking.md    the two core documents
    financials/               screener.md (code-written), custom-ratios.md (AI-written)
    sources/<type>/           originals: annual-reports, concalls, presentations, announcements, other
    research/                 first-look-<date>.md, hypotheses.md, deep-dives.md
    archived_thesis/          older thesis versions
```

## What the code enforces and what the prompt asks

| Enforced by code | Only asked of the model (in the prompt) |
|---|---|
| Files stay inside `workspace/` | Ask the user before rewriting thesis and tracking |
| `screener.md`, `sources/`, `archived_thesis/` cannot be edited by the AI | Document formats, size targets, merging rows instead of adding duplicates |
| Writes need non-empty content | One-line offers instead of repeated nagging |
| Download host allow-list, HTTPS, public IPs, size limits | Citation format |
| Loopback-only server, Host and Origin checks | |

Keep this split in mind when adding a feature: if a mistake would lose data, enforce it in code.

## Tests

- Backend: `cd backend && uv run pytest -q`. Tests use a scripted `FakeLLM` (`tests/conftest.py`), so none of them call AWS or the network.
- Frontend: `cd frontend && npm run typecheck && npm test` (vitest, for the pure helpers in `lib/`).
- `make test` runs all of the above. `make check` makes one real Bedrock call.

## Common changes

| To change… | Edit… |
|---|---|
| What the AI is told or how it behaves | `backend/app/prompts/system.md`, `prompts/topics/`, `playbooks/` |
| Add a slash command | New file in `backend/app/playbooks/` |
| Add a tool the model can call | Spec and handler in `agent/registry.py` (or `agent/tools.py` for read-only tools), plus a label in `describeStep` in `ChatParts.tsx` |
| Models offered | `DEFAULT_MODELS` in `config.py` |
| Allowed download sites | `ALLOWED_HOST_SUFFIXES` in `downloader.py` |
| A new event from the agent | Emit it in `agent/loop.py`, add it to `ChatEvent` in `types.ts`, and handle it in the `switch` in `ChatPanel.tsx` |
