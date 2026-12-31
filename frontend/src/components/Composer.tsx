import { ArrowUp, FileText, Square } from 'lucide-react'
import type { KeyboardEvent, RefObject } from 'react'
import type { ModelInfo } from '../types'

interface Props {
  value: string
  onChange: (value: string) => void
  onSend: () => void
  onStop: () => void
  /** a reply is being written in this chat */
  busy: boolean
  inputRef: RefObject<HTMLTextAreaElement>
  /** the open document, shown as the context of the question */
  openFile: string | null
  models: ModelInfo[]
  model: string
  onModel: (key: string) => void
}

const MIN_ROWS = 2
const MAX_ROWS = 8

/** The message box: Enter sends, Shift+Enter starts a new line. While a reply is being written, the send button is Stop. */
export function Composer({ value, onChange, onSend, onStop, busy, inputRef, openFile, models, model, onModel }: Props) {
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      onSend()
    }
  }
  return (
    <div className="composer">
      <div className="composer-card">
        <textarea
          ref={inputRef}
          value={value}
          rows={Math.min(Math.max(value.split('\n').length, MIN_ROWS), MAX_ROWS)}
          placeholder="Ask a question, or tell me what to analyse…"
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
        />
        <div className="composer-foot">
          {openFile ? (
            <span className="context-line" title={openFile}>
              <FileText size={13} /> {openFile.split('/').pop()}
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
            <button className="send stop" title="Stop" onClick={onStop}>
              <Square size={13} fill="currentColor" />
            </button>
          ) : (
            <button className="send" title="Send" onClick={onSend} disabled={!value.trim()}>
              <ArrowUp size={17} />
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
