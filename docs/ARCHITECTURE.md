# Moatbook architecture

How the code is organised, what each file does, and how a chat message travels through it.

## Overview

```
┌──────────── Browser (React + Vite) ───────────┐        ┌────────────── Backend (FastAPI) ──────────────┐
│ Explorer │ ChatPanel │ Viewer (PDF / Markdown) │  HTTP  │ api.py ── workspace.py ── files on disk       │
│  file    │  chat,    │  tabs, Ask AI,          │ ─────► │   │                                           │
│  tree    │  steps,   │  question tray          │  SSE   │   └── agent/loop.py ──► llm/ (provider) ──► AWS│
└───────────────────────────────────────────────┘ ◄───── │            │                                  │
                                                         │            ├── agent/tools/     (one module   │
                                                         │            │    per tool; see below)        │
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

1. `hooks/useChatSend.ts` posts the last 30 messages, the active company and the open file to `POST /api/chat` (`api.ts: streamChat`).
2. `api.py` creates a Bedrock client (this checks AWS credentials with `sts:GetCallerIdentity` first) and calls `run_agent`.
3. `agent/context.py` builds the messages: it expands a leading `/command` into its skill, drops the oldest messages beyond ~120k characters, and prepends a `<context>` block to the newest one. That block holds today's date (in IST by default, `MOATBOOK_TIMEZONE`), the company's file list, `thesis.md`, `tracking.md` and the open file.
4. `agent/loop.py` calls the model through the `LLM` interface (today `llm/bedrock.py`, Amazon Bedrock) and streams the result. Each model step can produce:
   - **thinking**: a summary of the model's reasoning, sent as `thinking_delta` events;
   - **text**: the answer, sent as `text_delta` events;
   - **tool calls**: run through `agent/tools/`, reported as `tool_start` / `tool_end`, with results fed back into the next step. A file write also yields `file_edited` (with a diff) and `files_changed`.
5. The loop stops when the model answers without a tool call, after 40 steps, or on an error. It ends with a `usage` event (tokens in, out, cached).
6. The browser folds each event into the assistant message (`lib/chatState.ts: applyChatEvent`) and saves the finished chat through `PUT /api/chats/...`.

Details that matter when changing the loop:

- **Prompt caching.** The system prompt, the tool list and the end of the conversation carry cache points, so each step re-reads only what is new.
- **Long runs.** When the conversation passes ~350k characters, old tool results are replaced with short stubs (`shrink_history`).
- **Cut-off replies.** If a reply hits the output limit mid-text, the loop asks the model to continue, up to twice. A reply that stops while still thinking has nothing to continue from and ends with an error and a *Continue* button.
- **Thinking.** The Bedrock provider (`llm/bedrock.py`) requests `thinking: {type: adaptive, display: summarized}` (turn off with `MOATBOOK_SHOW_THINKING=false`). Without `display: summarized`, Claude 5 models still think but return the text empty, which is why the chat used to look idle. Reasoning blocks keep their signature and are sent back unchanged with tool results, as Claude requires.

## Backend (`backend/app/`)

| File | What it does |
|---|---|
| `main.py` | App factory and entry point. Wires settings, workspace, Bedrock, the Screener bridge and the security middleware. Refuses to bind to anything but loopback. |
| `config.py` | `Settings` (all `MOATBOOK_*` variables) and the model list (`sonnet`, `haiku`, `opus`), each naming its provider. |
| `api.py` | All HTTP routes: file tree, text/raw/upload, companies search and create, chats, commands, health, and the streaming `/chat`. |
| `security.py` | `LocalGuard` middleware: rejects requests with a foreign `Origin` and sets a restrictive CSP. Works with `TrustedHostMiddleware` (in `main.py`), which blocks DNS rebinding. |
| `schemas.py` | Pydantic request models for chat, chats and stocks, and `check_chat_request`, which applies the request limits from `Settings`. |
| `workspace.py` | The sandbox. Every path from the browser or the model goes through `Workspace.resolve` (no `..`, absolute paths, hidden files or symlinks out of the root). Also builds the tree, creates companies from templates, and saves uploads. |
| `chats.py` | Saved chats: one JSON file per chat in `workspace/.chats/<SYMBOL>/`. |
| `financials.py` | Builds `financials/screener.md` from Screener data, and keeps the raw data as a hidden JSON snapshot beside it. Code writes the numbers so the model cannot mistype them, and later code reads the snapshot instead of parsing tables. |
| `company_search.py` | The company search behind the Add company dialog: asks the Screener service, marks companies already added, and caches recent searches. |
| `downloader.py` | Fetches PDFs from BSE/NSE/Screener. HTTPS only, host allow-list, every redirect re-checked, public IPs only, size and time limits. A credit rating may be a web page, which `html_text.py` turns into readable Markdown. |
| `source_index.py` | A hidden record of what was downloaded (`sources/.downloads.json`), so the same document is not saved twice. |
| `mcp_bridge.py` | Runs the `screener-mcp` server as a subprocess and exposes its tools to the synchronous agent loop through a background event loop. Restarts it after a crash. |
| `cli.py` | `init-workspace` and `check-model [KEY]`, used by the Makefile. |

### `agent/`

| File | What it does |
|---|---|
| `loop.py` | The agent loop described above. |
| `context.py` | Turns a chat request into Bedrock messages: history cleanup and trimming, quoted passages (`<quote>` blocks), and the `<context>` block. |
| `skills.py` | Reads the skills (`skills/<name>/SKILL.md`): the only code that touches those files. Skills come only from the app's own `skills/` folder. |
| `prompts.py` | Assembles the system prompt: `system.md` plus the list of skills. |
| `commands.py` | Slash commands: `/name` is replaced by the skill `skills/name/SKILL.md`. |

### `agent/tools/`

Every tool the model can call is a small class (`Tool` in `base.py`): a `name`, a `spec(settings)` (the schema the model sees) and a `run(ctx, args)`. The list of tools is one function, `static_tools()` in `catalog.py`. `ToolSession` (`session.py`) builds the list for one chat message, hands out specs, and runs a tool by name, turning a wrong-arguments error into a message the model can act on. A tool reports what it changed on the shared `ToolContext` (`changed`, `edits`), which the loop turns into UI events.

| Module | Tools |
|---|---|
| `files.py` | `list_files`, and `read_file`, the one way to read a document: text files by line, PDFs by page |
| `pdf.py` | PDF page reading and the PDF text cache shared by `read_file`, search and downloads |
| `search/` | `search_in_file` (one file) and `search_documents` (all of a company's files, best files first). The tools validate and formats; a **backend** does the searching (`keyword.py` today). `backends.py` lists the backends, and `MOATBOOK_SEARCH_BACKEND` picks one |
| `ratios/` | `calculate_ratios` and `save_custom_ratios`. The model names the ratios and writes formulas over rows of the data (`[Operating Profit] / [Sales]`); code evaluates them against the raw snapshot, so the model never does arithmetic. `formula.py` is the safe evaluator, `series.py` reads the snapshot and names periods (FY26, Q3FY26), `tool.py` is the tools |
| `edit.py` | `edit_file` and `write_file`, with the rules for which files the AI may write, the exact-text edit logic and the diff |
| `financials.py` | `refresh_financials` |
| `documents.py` | `download_document` |
| `peers.py` | `add_peer`: makes a reference folder for a peer (after checking the symbol with the data service) and links it to the company. The cap (`peers_max`, 5) is enforced by `Workspace.add_peer`. Whether the user confirmed the peer first is a rule in the prompt and skills |
| `skill.py` | `load_skill` |
| `screener.py` | The data service's tools, passed through. `SCREENER_TOOLS` is the allow-list (17); four of them, whose data is already in `screener.md`, are not offered to the model |

### `llm/`

The agent only talks to the `LLM` interface in `base.py`, which defines the neutral message, tool and event shapes. `factory.py` picks the provider named by a model's settings (`provider`), so switching a model is a settings change and a new provider is one entry in `PROVIDERS`. `bedrock.py` is the only provider today: a streaming client on the Bedrock Converse API. It turns the event stream into `text_delta`, `thinking_delta`, `tool_progress` (a large tool call is still being written) and a final `message`. It also verifies credentials before each request and translates AWS errors into messages a user can act on. The `LLM` protocol lets tests swap in a fake.

### Prompts and skills (`prompts/` and `skills/`)

| File | Role |
|---|---|
| `prompts/system.md` | Always loaded: role, how to work, citation format, Indian market conventions, tools, and the approval rule for the core documents. |
| `skills/first-look/SKILL.md` | The `/first-look` procedure. |
| `skills/deep-dive/SKILL.md` | The `/deep-dive` procedure: investigate one question (with peers where a comparison helps, after the user confirms them), write a research note, update the hypotheses. Never touches `thesis.md` or `tracking.md`. |
| `skills/reassess/SKILL.md` | The `/reassess` procedure: the only way `thesis.md` (written whole) and `tracking.md` (edited row by row) are changed, after the user approves. |
| `skills/reassess/formats.md` | Bundled with `reassess`: the formats of `thesis.md` and `tracking.md`. |

Skills follow the [Agent Skills](https://agentskills.io) format: a folder `skills/<name>/` with a `SKILL.md` that starts with YAML front matter (`name`, equal to the folder name, and `description`) followed by the instructions. Other files in the folder are bundled files: the model sees them listed when it loads the skill and loads one with `load_skill` (`file`). Every skill is listed to the model by name and description, and `load_skill` fetches the text. By default a skill is also a `/name` slash command. `user-invocable: false` hides it from the slash commands and `disable-model-invocation: true` hides it from the model. A skill with invalid front matter is logged and skipped. `agent/skills.py` is the only code that reads these files.

## Frontend (`frontend/src/`)
`App.tsx` only composes: each concern has a hook, and each panel is a few small components.
| File | What it does |
|---|---|
| `main.tsx`, `App.tsx` | Entry point and layout: three resizable panels (company list, chat, document viewer), wired to the hooks below. |
| `api.ts` | Typed `fetch` wrappers, and `streamChat`, which parses the server-sent events. |
| `types.ts` | Shared types, including the `ChatEvent` union that mirrors what the backend streams. |
| `styles.css` | All styling (CSS variables for the theme). |
`hooks/` (state, one concern each)
| File | What it does |
|---|---|
| `useWorkspace.ts`, `useBackend.ts`, `useToasts.ts`, `useGlobalEvents.ts`, `usePanels.ts` | The companies and files; the models and data-tools status; corner messages; window-level events and shortcuts; the sidebar and chat panels. |
| `useDocTabs.ts`, `useTextDocument.ts`, `usePdfDocument.ts` | Open tabs per company and where the reader was in each; a text file that reloads and restores its scroll position; a PDF, with the last three kept loaded. |
| `useChatStore.ts`, `useChatList.ts`, `useChatSend.ts` | The messages of every open chat and which are busy; a company's saved chats (open, start, rename, delete); sending a message and streaming the reply into it. |
| `useSelectionQuestion.ts`, `useQuestionBatch.ts` | Selecting text and asking about it; the questions collected and handed to the chat as one batch. |
| `useAddCompany.ts`, `useCompanySearch.ts` | The add-company dialog and the first look it queues; search as you type. |
`components/`
| File | What it does |
|---|---|
| `Explorer.tsx`, `FileTree.tsx`, `Avatar.tsx` | The left side: company list and file tree with drag-and-drop upload, refresh, collapse. |
| `ChatPanel.tsx`, `ChatMessages.tsx`, `Composer.tsx`, `EmptyChat.tsx` | The chat: the panel, the thread, the message box with model picker and stop, and the first-message screen. |
| `ChatParts.tsx`, `EditCard.tsx`, `Diff.tsx`, `ChatSwitcher.tsx` | Tool-step chips, the *Thinking* panel and the "working" bar; a record of a file the AI wrote, with its diff; the menu of a company's chats. |
| `Viewer.tsx`, `TabStrip.tsx`, `DocHeader.tsx`, `Markdown.tsx` | The document area: tabs, title and buttons, and Markdown that turns `[file p.N]` citations into links. |
| `PdfViewer.tsx`, `PdfPage.tsx` | pdf.js viewer with page jump, zoom and text selection (lazy-loaded); one page drawn on demand. |
| `QuestionTray.tsx` | The list of questions you collect while reading, sent together. |
| `AddCompanyDialog.tsx`, `CompanyResults.tsx` | Add a company: search results, typed symbols, and the first-look switch. |
`lib/` (pure functions, unit-tested)
| File | What it does |
|---|---|
| `chatState.ts` | What each server event does to the AI's reply (`applyChatEvent`). |
| `steps.ts`, `chips.ts`, `chatTitle.ts` | The text of each tool step, the label of a quoted passage, chat titles and short dates. |
| `cite.ts`, `locate.ts`, `paths.ts` | Finding `[stocks/... p.5,9]` citations; mapping selected text back to source line numbers; file kind and company of a path. |
| `tabs.ts` | Tab sets per company: open, activate, close, least-recently-used eviction, persistence. |
| `upload.ts`, `company.ts`, `limits.ts`, `avatar.ts` | Where a dropped file goes; the rows of the add-company list; the question and quote length limits; a stable colour per symbol. |
## Data on disk

```
workspace/
  README.md                   short note for anyone browsing the folder
  .chats/<SYMBOL>/<id>.json   saved chats (hidden: not in the tree, not readable by the AI)
  stocks/<SYMBOL>/
    thesis.md  tracking.md    the two core documents
    financials/               screener.md (code-written), custom-ratios.md (written by the ratio calculator),
                              .screener.json (hidden: the raw data behind screener.md, for code)
    sources/<type>/           originals: annual-reports, concalls, presentations, announcements, credit-ratings, other
                              (and .downloads.json, hidden: what was downloaded)
    research/                 first-look-<date>.md, hypotheses.md, deep-dives.md, peers.md
    .peer-of.json             (only in a peer's folder; hidden) the companies it was added for, and whether it is a
                              reference folder (grouped under them in the explorer) or a stock of its own
```

## What the code enforces and what the prompt asks

| Enforced by code | Only asked of the model (in the prompt) |
|---|---|
| Files stay inside `workspace/` | Ask the user before rewriting thesis and tracking |
| The AI can write only `thesis.md`, `tracking.md`, `custom-ratios.md` and `research/` | Document formats, size targets, merging rows instead of adding duplicates |
| Writes need non-empty content | One-line offers instead of repeated nagging |
| Download host allow-list, HTTPS, public IPs, size limits | Citation format |
| Loopback-only server, Host and Origin checks | `thesis.md` is written whole and `tracking.md` edited row by row; the `reassess` skill is loaded first |
| Skills are read only from the app's `skills/` folder | Which skill fits a task |
| A company has at most 5 peers; a peer symbol must be known to the data service | Which peers are comparable, and asking the user to confirm them before anything is made or downloaded |

Keep this split in mind when adding a feature: if a mistake would lose data, enforce it in code.

## Tests

- Backend: `cd backend && uv run pytest -q`. Tests use a scripted `FakeLLM` (`tests/conftest.py`), so none of them call AWS or the network.
- Frontend: `cd frontend && npm run typecheck && npm test` (vitest, for the pure helpers in `lib/`).
- `make test` runs all of the above. `make check` makes one real Bedrock call.

## Common changes

| To change… | Edit… |
|---|---|
| What the AI is told or how it behaves | `backend/app/prompts/system.md`, `skills/` |
| Add a skill (a slash command and a procedure the model can load) | New folder `backend/app/skills/<name>/` with a `SKILL.md` |
| Add a tool the model can call | A `Tool` class in its own module under `agent/tools/`, one line in `catalog.py`, a line about it in `prompts/system.md`, and optionally a label in `describeStep` in `frontend/src/lib/steps.ts` (without one the UI shows a generic "Fetched ..." step) |
| Change how search works (for example embeddings) | A new backend module in `agent/tools/search/`, one line in `backends.py`, then `MOATBOOK_SEARCH_BACKEND`. The tools, their description, the prompts and the UI stay as they are |
| Models offered | `DEFAULT_MODELS` in `config.py` |
| Allowed download sites | `ALLOWED_HOST_SUFFIXES` in `downloader.py` |
| A new event from the agent | Emit it in `agent/loop.py`, add it to `ChatEvent` in `types.ts`, and handle it in `applyChatEvent` in `lib/chatState.ts` |
