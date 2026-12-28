import { AlertTriangle, ArrowUp, Check, FileText, Loader2, Plus, Quote, Sparkles, Square, Trash2, Wrench, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { streamChat } from '../api'
import type { ChatMessage, Chip, ModelInfo, ToolStep } from '../types'
import { Avatar } from './Avatar'
import { EditCard } from './EditCard'
import { Markdown } from './Markdown'

interface Props {
  stock: string | null
  openFile: string | null
  models: ModelInfo[]
  model: string
  onModel: (key: string) => void
  chips: Chip[]
  onRemoveChip: (id: string) => void
  onClearChips: () => void
  onCite: (path: string, page?: number) => void
  onFilesChanged: () => void
  onFileEdited: (path: string, open: boolean) => void
  autoSend: { stock: string; text: string } | null
  onAutoSent: () => void
  hasFirstLook: boolean
  onAddCompany: () => void
  focusSignal: number
}

const STORAGE_KEY = 'chats.v1'
const GENERAL = '_general'
const MAX_HISTORY = 30

type Chats = Record<string, ChatMessage[]>

function loadChats(): Chats {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '{}')
  } catch {
    return {}
  }
}

const uid = () => Math.random().toString(36).slice(2, 10)
const base = (p: unknown) => String(p ?? '').split('/').pop()

const kb = (n?: number) => (n ? (n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n)) : '')

function describeStep(s: ToolStep): { label: string; path?: string; page?: number } {
  const i = s.input as Record<string, unknown>
  const path = typeof i.path === 'string' ? i.path : undefined
  if (s.status === 'running' && (s.name === 'edit_file' || s.name === 'write_file')) {
    return { label: `Writing ${path ? base(path) : 'a file'}${s.chars ? ` · ${kb(s.chars)} chars` : '…'}`, path }
  }
  if (s.status === 'running' && s.name === 'start_new_thesis_version') {
    return { label: `Writing the new thesis${s.chars ? ` · ${kb(s.chars)} chars` : '…'}` }
  }
  if (s.status === 'running' && s.name === 'download_document') {
    return { label: `Downloading ${String(i.label ?? 'document')}…` }
  }
  switch (s.name) {
    case 'list_files':
      return { label: `Listed ${path || 'stocks'}` }
    case 'read_file':
      return { label: `Read ${base(path)}${i.start_line ? ` L${i.start_line}-${i.end_line ?? ''}` : ''}`, path }
    case 'read_pdf_pages':
      return {
        label: `Read ${base(path)} p.${i.start_page ?? 1}${i.end_page ? `-${i.end_page}` : ''}`,
        path,
        page: Number(i.start_page ?? 1),
      }
    case 'search_in_file':
      return { label: `Searched ${base(path)} for “${i.query}”`, path }
    case 'refresh_financials':
      return { label: s.status === 'running' ? 'Refreshing Screener data…' : s.status === 'error' ? 'Screener refresh failed' : 'Refreshed Screener data', path: typeof i.stock === 'string' ? `stocks/${i.stock.toUpperCase()}/financials/screener.md` : undefined }
    case 'archive_thesis':
      return { label: s.status === 'running' ? 'Archiving the thesis…' : s.status === 'error' ? 'Archive failed' : 'Archived the previous thesis' }
    case 'load_instructions':
      return { label: `Loaded instructions · ${String(i.name ?? '')}` }
    case 'write_file':
      return { label: s.status === 'error' ? `Write failed (${base(path)})` : `Wrote ${base(path)}`, path }
    case 'edit_file':
      return { label: s.status === 'error' ? `Edit failed (${base(path)})` : `Edited ${base(path)}`, path }
    case 'start_new_thesis_version':
      return { label: s.status === 'error' ? 'New thesis version not created' : `Started new thesis version · ${i.stock ?? ''}` }
    case 'download_document': {
      const saved = /^Saved (stocks\/\S+\.pdf)/.exec(s.summary ?? '')?.[1] ?? /^Already in the workspace: (stocks\/\S+\.pdf)/.exec(s.summary ?? '')?.[1]
      return {
        label: s.status === 'error' ? `Download failed (${i.label ?? 'document'})` : `Downloaded ${saved ? base(saved) : String(i.label ?? 'document')}`,
        path: saved,
      }
    }
    default: {
      const what = s.name.replace(/^get_/, '').replace(/_/g, ' ')
      const sym = typeof i.symbol === 'string' ? ` · ${i.symbol}` : typeof i.query === 'string' ? ` · ${i.query}` : ''
      return { label: `Fetched ${what}${sym}` }
    }
  }
}

function chipLabel(c: Chip): string {
  const name = c.file.split('/').pop()
  if (c.start_line) return `${name} L${c.start_line}${c.end_line && c.end_line !== c.start_line ? `-${c.end_line}` : ''}`
  if (c.page) return `${name} p.${c.page}${c.end_page && c.end_page !== c.page ? `-${c.end_page}` : ''}`
  return name ?? c.file
}

function StepChip({ step, onCite }: { step: ToolStep; onCite: (path: string, page?: number) => void }) {
  const d = describeStep(step)
  return (
    <button
      className={`step ${step.status}`}
      title={step.summary}
      disabled={!d.path}
      onClick={() => d.path && onCite(d.path, d.page)}
    >
      {step.status === 'running' ? <Loader2 size={12} className="spin" /> : step.status === 'ok' ? <Check size={12} /> : <AlertTriangle size={12} />}
      <Wrench size={11} />
      {d.label}
    </button>
  )
}

/** Long runs (a first look makes 40+ calls) show the latest few steps and fold the rest away. */
function Steps({ steps, onCite }: { steps: ToolStep[]; onCite: (path: string, page?: number) => void }) {
  const [all, setAll] = useState(false)
  const SHOWN = 5
  const foldable = steps.length > SHOWN + 2
  const visible = foldable && !all ? steps.slice(-SHOWN) : steps
  const failed = steps.filter((s) => s.status === 'error').length
  return (
    <div className="steps">
      {foldable && (
        <button className="steps-toggle" onClick={() => setAll((a) => !a)}>
          {all ? 'Hide earlier steps' : `${steps.length - SHOWN} earlier steps${failed ? ` (${failed} failed)` : ''}`}
        </button>
      )}
      {visible.map((s) => <StepChip key={s.id} step={s} onCite={onCite} />)}
    </div>
  )
}

const clock = (ms: number) => {
  const s = Math.max(Math.floor(ms / 1000), 0)
  return s >= 60 ? `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, '0')}s` : `${s}s`
}

/** Always-moving status line for a running reply, so a long step never looks like a hang. */
function WorkingBar({ message }: { message: ChatMessage }) {
  const [now, setNow] = useState(Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(id)
  }, [])
  const running = [...(message.steps ?? [])].reverse().find((s) => s.status === 'running')
  const quiet = now - (message.lastEventAt ?? now)
  let activity = 'Working'
  if (running) activity = describeStep(running).label
  else if (!message.text) activity = quiet > 8000 ? 'The model is thinking' : 'Working'
  else activity = 'Writing the answer'
  return (
    <div className="working">
      <Loader2 size={13} className="spin" />
      <span className="working-activity">{activity}</span>
      <span className="working-time">{clock(now - (message.startedAt ?? now))}</span>
      {quiet > 8000 && <span className="working-quiet">no update for {clock(quiet)}, still running</span>}
    </div>
  )
}

export function ChatPanel({
  stock, openFile, models, model, onModel, chips, onRemoveChip, onClearChips, onCite, onFilesChanged, onFileEdited, autoSend, onAutoSent, hasFirstLook, onAddCompany, focusSignal,
}: Props) {
  const [chats, setChats] = useState<Chats>(loadChats)
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const abortRef = useRef<AbortController | null>(null)
  const chatsRef = useRef(chats)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const listRef = useRef<HTMLDivElement>(null)
  const key = stock ?? GENERAL
  const messages = chats[key] ?? []

  chatsRef.current = chats

  // Persist, but not on every streamed token.
  useEffect(() => {
    if (Object.values(chats).some((m) => m.some((x) => x.streaming))) return
    localStorage.setItem(STORAGE_KEY, JSON.stringify(chats))
  }, [chats])

  useEffect(() => {
    inputRef.current?.focus()
  }, [focusSignal])

  // Keep the newest text in view unless the user scrolled up.
  useEffect(() => {
    const el = listRef.current
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 160) el.scrollTop = el.scrollHeight
  }, [messages])

  const patchAssistant = useCallback((chatKey: string, id: string, fn: (m: ChatMessage) => ChatMessage) => {
    setChats((prev) => ({
      ...prev,
      [chatKey]: (prev[chatKey] ?? []).map((m) => (m.id === id ? { ...fn(m), lastEventAt: Date.now() } : m)),
    }))
  }, [])

  const send = async (override?: string) => {
    const text = (override ?? input).trim()
    if ((!text && chips.length === 0) || busy) return
    const chatKey = key
    const userMsg: ChatMessage = { id: uid(), role: 'user', text: text || 'Analyse the quoted passage.', chips }
    const asstId = uid()
    const asst: ChatMessage = { id: asstId, role: 'assistant', text: '', steps: [], streaming: true, startedAt: Date.now(), lastEventAt: Date.now() }
    const history = [...(chatsRef.current[chatKey] ?? []), userMsg].slice(-MAX_HISTORY)

    setChats((prev) => ({ ...prev, [chatKey]: [...(prev[chatKey] ?? []), userMsg, asst] }))
    if (override === undefined) setInput('')
    onClearChips()
    setBusy(true)
    let editsInReply = 0
    const ctrl = new AbortController()
    abortRef.current = ctrl

    const body = {
      messages: history.map((m) => ({
        role: m.role,
        text: m.text,
        chips: (m.chips ?? []).map(({ id: _id, ...c }) => c),
      })),
      context: { stock, open_file: openFile },
      model,
    }

    try {
      for await (const ev of streamChat(body, ctrl.signal)) {
        switch (ev.type) {
          case 'text_delta':
            patchAssistant(chatKey, asstId, (m) => ({ ...m, text: m.text + ev.text }))
            break
          case 'tool_progress':
            patchAssistant(chatKey, asstId, (m) => {
              const steps = m.steps ?? []
              const known = steps.some((s) => s.id === ev.id)
              const input = ev.path ? { path: ev.path } : {}
              return {
                ...m,
                steps: known
                  ? steps.map((s) => (s.id === ev.id ? { ...s, chars: ev.chars, input: { ...s.input, ...input } } : s))
                  : [...steps, { id: ev.id, name: ev.name, input, status: 'running', chars: ev.chars }],
              }
            })
            break
          case 'tool_start':
            patchAssistant(chatKey, asstId, (m) => {
              const steps = m.steps ?? []
              return {
                ...m,
                steps: steps.some((s) => s.id === ev.id)
                  ? steps.map((s) => (s.id === ev.id ? { ...s, input: ev.input, status: 'running' } : s))
                  : [...steps, { id: ev.id, name: ev.name, input: ev.input, status: 'running' }],
              }
            })
            break
          case 'tool_end':
            patchAssistant(chatKey, asstId, (m) => ({
              ...m,
              steps: (m.steps ?? []).map((s) =>
                s.id === ev.id ? { ...s, status: ev.ok ? 'ok' : 'error', summary: ev.summary } : s,
              ),
            }))
            break
          case 'files_changed':
            onFilesChanged()
            break
          case 'file_edited': {
            const { type: _t, ...edit } = ev
            patchAssistant(chatKey, asstId, (m) => ({ ...m, edits: [...(m.edits ?? []), edit] }))
            onFileEdited(ev.path, editsInReply++ === 0 || ev.path.includes('/research/first-look'))
            break
          }
          case 'usage':
            patchAssistant(chatKey, asstId, (m) => ({
              ...m,
              usage: { input: ev.input, output: ev.output, cache_read: ev.cache_read, cache_write: ev.cache_write, model: ev.model },
            }))
            break
          case 'error':
            patchAssistant(chatKey, asstId, (m) => ({ ...m, error: ev.message }))
            break
        }
      }
    } catch (e) {
      if ((e as Error).name !== 'AbortError') {
        patchAssistant(chatKey, asstId, (m) => ({ ...m, error: (e as Error).message || 'Request failed' }))
      }
    } finally {
      patchAssistant(chatKey, asstId, (m) => ({ ...m, streaming: false }))
      setBusy(false)
      abortRef.current = null
    }
  }

  // Start a queued command (the first-look run after adding a stock) once the chat for that stock is showing.
  useEffect(() => {
    if (autoSend && autoSend.stock === stock && !busy) {
      onAutoSent()
      void send(autoSend.text)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoSend, stock])

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      void send()
    }
  }

  const clear = () => {
    if (messages.length === 0 || !window.confirm(`Clear the chat for ${stock ?? 'general'}?`)) return
    setChats((prev) => ({ ...prev, [key]: [] }))
  }

  const openName = openFile?.split('/').pop()

  const SUGGESTIONS = [
    'Summarise the key risks in the latest annual report',
    'What did management say about margins on the last call?',
    'How has cash conversion trended over five years?',
  ]

  return (
    <div className="chat">
      <div className="panel-head">
        {stock && <Avatar symbol={stock} />}
        <span className="head-title">{stock ?? 'Chat'}</span>
        {stock && <span className="head-sub">Research chat</span>}
        <span className="spacer" />
        <button className="icon-btn" title="Clear this chat" onClick={clear}>
          <Trash2 size={15} />
        </button>
      </div>

      <div className="messages" ref={listRef}>
        <div className="thread">
          {messages.length === 0 && (
            <div className="hero">
              {stock ? (
                <>
                  <Avatar symbol={stock} large />
                  <h2>{stock}</h2>
                  <p>Ask anything about this company. Answers are grounded in your documents and cite the page.</p>
                  {!hasFirstLook && (
                    <div className="hero-card">
                      <span className="icon"><Sparkles size={18} /></span>
                      <span className="body">
                        <div className="t">Run a first-look analysis</div>
                        <div className="d">Pull the data and key documents, form hypotheses, and set up a deep-dive agenda.</div>
                      </span>
                      <button className="btn primary" onClick={() => void send('/first-look')}>Start</button>
                    </div>
                  )}
                  <div className="suggestions">
                    {SUGGESTIONS.map((q) => (
                      <button key={q} className="suggestion" onClick={() => { setInput(q); inputRef.current?.focus() }}>
                        {q}
                      </button>
                    ))}
                  </div>
                </>
              ) : (
                <>
                  <h2>Welcome</h2>
                  <p>Add a company to start. You can also ask a general question here.</p>
                  <button className="btn primary" onClick={onAddCompany}>
                    <Plus size={16} /> Add a company
                  </button>
                </>
              )}
            </div>
          )}
          {messages.map((m) => (
            <div key={m.id} className={`msg ${m.role}`}>
              {m.role === 'user' ? (
                <>
                  {m.chips && m.chips.length > 0 && (
                    <div className="quote-list">
                      {m.chips.map((c) => (
                        <div key={c.id} className="quote">
                          <div className="quote-head">
                            <Quote size={11} /> {chipLabel(c)}
                          </div>
                          <div className="quote-text">{c.text}</div>
                        </div>
                      ))}
                    </div>
                  )}
                  <div className="bubble">{m.text}</div>
                </>
              ) : (
                <>
                  {m.steps && m.steps.length > 0 && <Steps steps={m.steps} onCite={onCite} />}
                  {m.edits && m.edits.map((e, k) => <EditCard key={k} edit={e} onOpen={onCite} />)}
                  {m.streaming && <WorkingBar message={m} />}
                  {m.text && <Markdown text={m.text} citations onCite={onCite} />}
                  {m.error && <div className="error-box"><AlertTriangle size={15} /> {m.error}</div>}
                  {m.usage && !m.streaming && (
                    <div className="usage">
                      {m.usage.model} · {m.usage.input.toLocaleString()} in / {m.usage.output.toLocaleString()} out
                      {m.usage.cache_read > 0 && ` · ${m.usage.cache_read.toLocaleString()} cached`}
                    </div>
                  )}
                </>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="composer">
        <div className="composer-card">
          {chips.length > 0 && (
            <div className="chips">
              {chips.map((c) => (
                <div key={c.id} className="chip" title={c.text}>
                  <Quote size={12} />
                  <span className="chip-label">{chipLabel(c)}</span>
                  <span className="chip-text">{c.text}</span>
                  <button className="icon-btn" style={{ width: 24, height: 24 }} onClick={() => onRemoveChip(c.id)} title="Remove">
                    <X size={13} />
                  </button>
                </div>
              ))}
            </div>
          )}
          <textarea
            ref={inputRef}
            value={input}
            rows={Math.min(Math.max(input.split('\n').length, 2), 8)}
            placeholder={chips.length ? 'What should I do with the quoted text?' : 'Ask a question, or tell me what to analyse…'}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKeyDown}
          />
          <div className="composer-foot">
            {openName ? (
              <span className="context-line" title={openFile ?? ''}>
                <FileText size={13} /> {openName}
              </span>
            ) : (
              <span className="context-line">Enter to send · Shift+Enter for a new line</span>
            )}
            <span className="spacer" />
            <select value={model} onChange={(e) => onModel(e.target.value)} title="Model" disabled={busy}>
              {models.map((m) => (
                <option key={m.key} value={m.key}>{m.label}</option>
              ))}
            </select>
            {busy ? (
              <button className="send stop" title="Stop" onClick={() => abortRef.current?.abort()}>
                <Square size={13} fill="currentColor" />
              </button>
            ) : (
              <button className="send" title="Send" onClick={() => void send()} disabled={!input.trim() && chips.length === 0}>
                <ArrowUp size={17} />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
