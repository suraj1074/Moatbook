import { AlertTriangle, ArrowUp, FileText, PanelLeftOpen, Plus, Quote, Sparkles, Square, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { api, streamChat } from '../api'
import { titleFor } from '../lib/chatTitle'
import type { ChatMessage, ChatMeta, Chip, ModelInfo } from '../types'
import { Avatar } from './Avatar'
import { ChatSwitcher } from './ChatSwitcher'
import { Steps, Thinking, WorkingBar, chipLabel, uid } from './ChatParts'
import { EditCard } from './EditCard'
import { Markdown } from './Markdown'

interface Props {
  stock: string | null
  openFile: string | null
  models: ModelInfo[]
  model: string
  onModel: (key: string) => void
  /** questions collected in the viewer, handed over to be sent as one message */
  batch: { n: number; chips: Chip[] } | null
  onBatchSent: () => void
  onBatchRejected: () => void
  sideCollapsed: boolean
  onExpandSide: () => void
  onCite: (path: string, page?: number) => void
  onFilesChanged: () => void
  onFileEdited: (path: string, open: boolean) => void
  autoSend: { stock: string; text: string } | null
  onAutoSent: () => void
  hasFirstLook: boolean
  onAddCompany: () => void
}

const GENERAL = '_general'
const MAX_HISTORY = 30
const ACTIVE_KEY = 'activeChat.v1'
const CONTINUE_TEXT = 'Continue exactly where you stopped. Do not repeat anything you already wrote.'

const draftId = (key: string) => `draft:${key}`
const isDraft = (id: string) => id.startsWith('draft:')
const forSaving = (messages: ChatMessage[]) => messages.map((m) => ({ ...m, streaming: false }))

function loadActive(): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(ACTIVE_KEY) ?? '{}')
  } catch {
    return {}
  }
}

export function ChatPanel({
  stock, openFile, models, model, onModel, batch, onBatchSent, onBatchRejected, sideCollapsed, onExpandSide, onCite, onFilesChanged, onFileEdited, autoSend, onAutoSent, hasFirstLook, onAddCompany,
}: Props) {
  // Messages of every chat opened in this session, by chat id (or "draft:<company>" for a chat not started yet).
  // Kept in a ref so a streaming reply can keep filling its chat even if you switch to another one.
  const mem = useRef<Record<string, ChatMessage[]>>({})
  const [, bump] = useState(0)
  const [lists, setLists] = useState<Record<string, ChatMeta[]>>({})
  const [activeByKey, setActiveByKey] = useState<Record<string, string>>(loadActive)
  const [busyIds, setBusyIds] = useState<Set<string>>(new Set())
  const [input, setInput] = useState('')
  const [notice, setNotice] = useState<string | null>(null)
  const aborts = useRef<Record<string, AbortController>>({})
  const activeRef = useRef(activeByKey)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const listRef = useRef<HTMLDivElement>(null)

  const key = stock ?? GENERAL
  const activeId = activeByKey[key] ?? draftId(key)
  const messages = mem.current[activeId] ?? []
  const busy = busyIds.has(activeId)
  const list = lists[key] ?? []
  activeRef.current = activeByKey

  const mutate = useCallback((chatId: string, fn: (m: ChatMessage[]) => ChatMessage[]) => {
    mem.current[chatId] = fn(mem.current[chatId] ?? [])
    bump((n) => n + 1)
  }, [])

  const setActive = useCallback((k: string, id: string) => setActiveByKey((prev) => ({ ...prev, [k]: id })), [])

  const refreshList = useCallback(async (k: string) => {
    const { chats } = await api.listChats(k)
    setLists((prev) => ({ ...prev, [k]: chats }))
    return chats
  }, [])

  const loadChat = useCallback(async (k: string, id: string) => {
    if (mem.current[id]) return
    const chat = await api.getChat(k, id)
    mem.current[id] = chat.messages.map((m) => ({ ...m, streaming: false }))
    bump((n) => n + 1)
  }, [])

  useEffect(() => {
    localStorage.setItem(ACTIVE_KEY, JSON.stringify(activeByKey))
  }, [activeByKey])

  // When the company changes: load its chat list and open the chat you were last in (or the newest one).
  useEffect(() => {
    let cancelled = false
    void (async () => {
      let chats: ChatMeta[]
      try {
        chats = await refreshList(key)
      } catch {
        return
      }
      if (cancelled) return
      const current = activeRef.current[key]
      const emptyDraft = current !== undefined && isDraft(current) && (mem.current[current]?.length ?? 0) === 0
      const keep = current !== undefined && ((isDraft(current) && !emptyDraft) || chats.some((c) => c.id === current))
      const pick = keep ? current : (chats[0]?.id ?? draftId(key))
      setActive(key, pick)
      if (!isDraft(pick)) {
        try {
          await loadChat(key, pick)
        } catch {
          setActive(key, draftId(key))
        }
      }
    })()
    return () => {
      cancelled = true
    }
  }, [key, refreshList, loadChat, setActive])


  // Keep the newest text in view unless the user scrolled up.
  useEffect(() => {
    const el = listRef.current
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 160) el.scrollTop = el.scrollHeight
  })

  const patchAssistant = useCallback(
    (chatId: string, id: string, fn: (m: ChatMessage) => ChatMessage) =>
      mutate(chatId, (msgs) => msgs.map((m) => (m.id === id ? { ...fn(m), lastEventAt: Date.now() } : m))),
    [mutate],
  )

  const send = async (override?: string, opts: { newChat?: boolean; chips?: Chip[]; onAccepted?: () => void; onRefused?: () => void } = {}) => {
    const chips = opts.chips ?? []
    const text = (override ?? input).trim()
    if (!text && chips.length === 0) return
    const sendKey = key
    let chatId = opts.newChat ? draftId(sendKey) : activeId
    if (busyIds.has(chatId)) {
      opts.onRefused?.()
      return
    }
    opts.onAccepted?.()
    const defaultText = chips.length > 1 ? 'Answer each of my questions about the quoted passages.' : 'Answer my question about the quoted passage.'
    const userMsg: ChatMessage = { id: uid(), role: 'user', text: text || defaultText, chips }
    const asstId = uid()
    const asst: ChatMessage = { id: asstId, role: 'assistant', text: '', steps: [], streaming: true, startedAt: Date.now(), lastEventAt: Date.now() }
    const prior = opts.newChat ? [] : (mem.current[chatId] ?? [])

    // A chat is created in the workspace when its first message is sent.
    if (isDraft(chatId)) {
      try {
        const created = await api.createChat(sendKey, titleFor(text || chips[0]?.question || userMsg.text))
        delete mem.current[chatId]
        chatId = created.id
        mem.current[chatId] = []
        setActive(sendKey, chatId)
        setLists((prev) => ({ ...prev, [sendKey]: [{ id: created.id, title: created.title, created: created.created, updated: created.updated, count: 0 }, ...(prev[sendKey] ?? [])] }))
        setNotice(null)
      } catch (e) {
        setNotice(`This chat could not be saved to the workspace (${(e as Error).message}). It works, but will be lost on reload.`)
      }
    }

    const history = [...prior, userMsg].slice(-MAX_HISTORY)
    mutate(chatId, () => [...prior, userMsg, asst])
    if (!isDraft(chatId)) void api.saveChat(sendKey, chatId, { messages: forSaving([...prior, userMsg]) }).catch(() => undefined)
    if (override === undefined) setInput('')
    setBusyIds((p) => new Set(p).add(chatId))
    let editsInReply = 0
    const ctrl = new AbortController()
    aborts.current[chatId] = ctrl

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
            patchAssistant(chatId, asstId, (m) => ({ ...m, text: m.text + ev.text }))
            break
          case 'thinking_delta':
            patchAssistant(chatId, asstId, (m) => ({ ...m, thinking: (m.thinking ?? '') + ev.text }))
            break
          case 'tool_progress':
            patchAssistant(chatId, asstId, (m) => {
              const steps = m.steps ?? []
              const known = steps.some((s) => s.id === ev.id)
              const inp = ev.path ? { path: ev.path } : {}
              return {
                ...m,
                steps: known
                  ? steps.map((s) => (s.id === ev.id ? { ...s, chars: ev.chars, input: { ...s.input, ...inp } } : s))
                  : [...steps, { id: ev.id, name: ev.name, input: inp, status: 'running', chars: ev.chars }],
              }
            })
            break
          case 'tool_start':
            patchAssistant(chatId, asstId, (m) => {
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
            patchAssistant(chatId, asstId, (m) => ({
              ...m,
              steps: (m.steps ?? []).map((s) => (s.id === ev.id ? { ...s, status: ev.ok ? 'ok' : 'error', summary: ev.summary } : s)),
            }))
            break
          case 'files_changed':
            onFilesChanged()
            break
          case 'file_edited': {
            const { type: _t, ...edit } = ev
            patchAssistant(chatId, asstId, (m) => ({ ...m, edits: [...(m.edits ?? []), edit] }))
            onFileEdited(ev.path, editsInReply++ === 0 || ev.path.includes('/research/first-look'))
            break
          }
          case 'usage':
            patchAssistant(chatId, asstId, (m) => ({
              ...m,
              usage: { input: ev.input, output: ev.output, cache_read: ev.cache_read, cache_write: ev.cache_write, model: ev.model },
            }))
            break
          case 'error':
            patchAssistant(chatId, asstId, (m) => ({ ...m, error: ev.message }))
            break
        }
      }
    } catch (e) {
      if ((e as Error).name !== 'AbortError') {
        patchAssistant(chatId, asstId, (m) => ({ ...m, error: (e as Error).message || 'Request failed' }))
      }
    } finally {
      patchAssistant(chatId, asstId, (m) => ({ ...m, streaming: false }))
      setBusyIds((p) => {
        const next = new Set(p)
        next.delete(chatId)
        return next
      })
      delete aborts.current[chatId]
      if (!isDraft(chatId)) {
        try {
          await api.saveChat(sendKey, chatId, { messages: forSaving(mem.current[chatId] ?? []) })
          await refreshList(sendKey)
        } catch (e) {
          setNotice(`This chat could not be saved (${(e as Error).message}).`)
        }
      }
    }
  }

  // Start a queued command (the first-look run after adding a company) in a chat of its own.
  useEffect(() => {
    if (autoSend && autoSend.stock === stock) {
      onAutoSent()
      void send(autoSend.text, { newChat: true })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoSend, stock])

  // Questions collected while reading arrive here as one batch.
  useEffect(() => {
    if (!batch) return
    void send('', {
      chips: batch.chips,
      onAccepted: onBatchSent,
      onRefused: () => {
        setNotice('The AI is still answering in this chat. Send your questions again when it finishes, or start a new chat.')
        onBatchRejected()
      },
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [batch])

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      void send()
    }
  }

  const newChat = () => {
    mem.current[draftId(key)] = []
    setActive(key, draftId(key))
    setInput('')
    bump((n) => n + 1)
    inputRef.current?.focus()
  }

  const selectChat = async (id: string) => {
    setActive(key, id)
    try {
      await loadChat(key, id)
    } catch (e) {
      setNotice(`Could not open that chat (${(e as Error).message}).`)
      await refreshList(key).catch(() => undefined)
    }
  }

  const renameChat = async (id: string, title: string) => {
    try {
      await api.saveChat(key, id, { title })
      await refreshList(key)
    } catch (e) {
      setNotice(`Could not rename the chat (${(e as Error).message}).`)
    }
  }

  const deleteChat = async (id: string) => {
    const meta = list.find((c) => c.id === id)
    if (!window.confirm(`Delete the chat “${meta?.title ?? 'this chat'}”? Anything important should already be in the documents.`)) return
    try {
      await api.deleteChat(key, id)
      aborts.current[id]?.abort()
      delete mem.current[id]
      const chats = await refreshList(key)
      if (activeId === id) {
        const next = chats[0]?.id
        if (next) await selectChat(next)
        else newChat()
      }
    } catch (e) {
      setNotice(`Could not delete the chat (${(e as Error).message}).`)
    }
  }

  const openName = openFile?.split('/').pop()
  const currentTitle = isDraft(activeId) ? 'New chat' : (list.find((c) => c.id === activeId)?.title ?? 'Chat')

  const SUGGESTIONS = [
    'Summarise the key risks in the latest annual report',
    'What did management say about margins on the last call?',
    'How has cash conversion trended over five years?',
  ]

  return (
    <div className="chat">
      <div className="panel-head">
        {sideCollapsed && (
          <button className="icon-btn" title="Show the sidebar (Ctrl/Cmd+B)" onClick={onExpandSide}>
            <PanelLeftOpen size={16} />
          </button>
        )}
        {stock && <Avatar symbol={stock} />}
        <span className="head-title">{stock ?? 'Chat'}</span>
        <ChatSwitcher
          chats={list}
          activeId={activeId}
          isDraft={isDraft(activeId)}
          title={currentTitle}
          onSelect={(id) => void selectChat(id)}
          onNew={newChat}
          onRename={(id, title) => void renameChat(id, title)}
          onDelete={(id) => void deleteChat(id)}
        />
        <span className="spacer" />
        <button className="icon-btn" title="New chat" onClick={newChat}>
          <Plus size={16} />
        </button>
      </div>
      {notice && (
        <div className="notice-bar">
          <AlertTriangle size={13} /> {notice}
          <button className="icon-btn" style={{ width: 22, height: 22 }} onClick={() => setNotice(null)} title="Dismiss"><X size={12} /></button>
        </div>
      )}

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
                      <button className="btn primary" onClick={() => void send('/first-look', { newChat: messages.length > 0 })}>Start</button>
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
          {messages.map((m, idx) => (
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
                          {c.question && <div className="quote-q">{c.question}</div>}
                        </div>
                      ))}
                    </div>
                  )}
                  <div className="bubble">{m.text}</div>
                </>
              ) : (
                <>
                  {m.thinking && <Thinking text={m.thinking} live={!!m.streaming && !m.text} />}
                  {m.steps && m.steps.length > 0 && <Steps steps={m.steps} onCite={onCite} />}
                  {m.edits && m.edits.map((e, k) => <EditCard key={k} edit={e} onOpen={onCite} />)}
                  {m.streaming && <WorkingBar message={m} />}
                  {m.text && <Markdown text={m.text} citations onCite={onCite} />}
                  {m.error && (
                    <div className="error-box">
                      <AlertTriangle size={15} />
                      <span style={{ flex: 1 }}>{m.error}</span>
                      {idx === messages.length - 1 && !busy && /cut off|length limit/i.test(m.error) && (
                        <button className="btn" onClick={() => void send(CONTINUE_TEXT)}>Continue</button>
                      )}
                    </div>
                  )}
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
          <textarea
            ref={inputRef}
            value={input}
            rows={Math.min(Math.max(input.split('\n').length, 2), 8)}
            placeholder="Ask a question, or tell me what to analyse…"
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
              <button className="send stop" title="Stop" onClick={() => aborts.current[activeId]?.abort()}>
                <Square size={13} fill="currentColor" />
              </button>
            ) : (
              <button className="send" title="Send" onClick={() => void send()} disabled={!input.trim()}>
                <ArrowUp size={17} />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
