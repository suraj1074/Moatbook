import { ArrowUp, MessageSquareQuote, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { MAX_QUESTION_CHARS } from '../lib/limits'
import type { Chip, Passage } from '../types'
import { chipLabel } from '../lib/chips'


interface Props {
  /** the passage the user just picked and is about to ask about */
  draft: Passage | null
  questions: Chip[]
  onAdd: (passage: Passage, question: string) => void
  onCancelDraft: () => void
  onRemove: (id: string) => void
  onSend: () => void
}

/** Sits at the bottom of the document: questions collected while reading, sent to the AI together. */
export function QuestionTray({ draft, questions, onAdd, onCancelDraft, onRemove, onSend }: Props) {
  const [text, setText] = useState('')
  const box = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    if (draft) {
      setText('')
      box.current?.focus()
    }
  }, [draft])

  if (!draft && questions.length === 0) return null

  const add = () => {
    if (!draft || !text.trim()) return
    onAdd(draft, text.trim())
    setText('')
  }
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      add()
    }
    if (e.key === 'Escape') onCancelDraft()
  }

  return (
    <div className="qtray">
      <div className="qtray-head">
        <MessageSquareQuote size={14} />
        <span className="qtray-title">Your questions{questions.length > 0 ? ` · ${questions.length}` : ''}</span>
        <span className="spacer" />
        {questions.length > 0 && (
          <button className="btn primary qtray-send" onClick={onSend} title="Send every question below to the AI in one message">
            Send {questions.length === 1 ? '1 question' : `${questions.length} questions`} <ArrowUp size={14} />
          </button>
        )}
      </div>

      {questions.length > 0 && (
        <ol className="qtray-list">
          {questions.map((q) => (
            <li key={q.id} className="qitem">
              <div className="qitem-main">
                <div className="qitem-ref">{chipLabel(q)}</div>
                <div className="qitem-quote" title={q.text}>{q.text}</div>
                <div className="qitem-q">{q.question}</div>
              </div>
              <button className="icon-btn" style={{ width: 24, height: 24 }} title="Remove this question" onClick={() => onRemove(q.id)}>
                <X size={13} />
              </button>
            </li>
          ))}
        </ol>
      )}

      {draft && (
        <div className="qdraft">
          <div className="qitem-ref">{chipLabel({ ...draft, id: '' })}</div>
          <div className="qitem-quote" title={draft.text}>{draft.text}</div>
          <textarea
            ref={box}
            rows={2}
            value={text}
            placeholder="Your question about this passage…"
            onChange={(e) => setText(e.target.value)}
            onKeyDown={onKeyDown}
            maxLength={MAX_QUESTION_CHARS}
          />
          <div className="qdraft-foot">
            <span className="muted">Enter to add · Esc to cancel</span>
            <span className="spacer" />
            <button className="btn" onClick={onCancelDraft}>Cancel</button>
            <button className="btn primary" onClick={add} disabled={!text.trim()}>Add question</button>
          </div>
        </div>
      )}
    </div>
  )
}
