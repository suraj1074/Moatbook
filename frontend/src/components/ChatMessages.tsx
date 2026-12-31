import { AlertTriangle, Quote } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { chipLabel } from '../lib/chips'
import type { ChatMessage } from '../types'
import { Steps, Thinking, WorkingBar } from './ChatParts'
import { EditCard } from './EditCard'
import { Markdown } from './Markdown'

/** What the user sent: the passages they quoted, each with its question, and their message. */
function UserMessage({ message }: { message: ChatMessage }) {
  return (
    <>
      {message.chips && message.chips.length > 0 && (
        <div className="quote-list">
          {message.chips.map((c) => (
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
      <div className="bubble">{message.text}</div>
    </>
  )
}

interface AssistantProps {
  message: ChatMessage
  /** this is the newest message of an idle chat, so a cut-off reply can be continued */
  canContinue: boolean
  onContinue: () => void
  onCite: (path: string, page?: number) => void
}

/** What the AI answered: its reasoning, the tools it used, the files it changed, and the answer. */
function AssistantMessage({ message: m, canContinue, onContinue, onCite }: AssistantProps) {
  return (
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
          {canContinue && /cut off|length limit/i.test(m.error) && (
            <button className="btn" onClick={onContinue}>Continue</button>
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
  )
}

/** Within this many pixels of the bottom, new text keeps the view at the bottom; scrolled further up, it is left alone. */
const FOLLOW_DISTANCE = 160

interface Props {
  messages: ChatMessage[]
  busy: boolean
  /** shown when there are no messages yet */
  empty: React.ReactNode
  onContinue: () => void
  onCite: (path: string, page?: number) => void
}

export function ChatMessages({ messages, busy, empty, onContinue, onCite }: Props) {
  const list = useRef<HTMLDivElement>(null)
  // Keep the newest text in view unless the user scrolled up.
  useEffect(() => {
    const el = list.current
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < FOLLOW_DISTANCE) el.scrollTop = el.scrollHeight
  })
  return (
    <div className="messages" ref={list}>
      <div className="thread">
        {messages.length === 0 && empty}
        {messages.map((m, i) => (
          <div key={m.id} className={`msg ${m.role}`}>
            {m.role === 'user' ? (
              <UserMessage message={m} />
            ) : (
              <AssistantMessage message={m} canContinue={i === messages.length - 1 && !busy} onContinue={onContinue} onCite={onCite} />
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
