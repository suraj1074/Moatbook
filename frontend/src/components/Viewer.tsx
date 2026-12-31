import { MessageSquareQuote } from 'lucide-react'
import { Suspense, lazy, useRef } from 'react'
import { api } from '../api'
import { useSelectionQuestion } from '../hooks/useSelectionQuestion'
import { useTextDocument } from '../hooks/useTextDocument'
import { fileKind } from '../lib/paths'
import type { ViewState } from '../lib/tabs'
import type { Chip, OpenDoc } from '../types'
import { DocHeader } from './DocHeader'
import { Markdown } from './Markdown'
import { QuestionTray } from './QuestionTray'
import { TabStrip } from './TabStrip'

// pdf.js is large; load it only when a PDF is opened.
const PdfViewer = lazy(() => import('./PdfViewer'))

interface Props {
  doc: OpenDoc | null
  /** every open tab of this company (doc is the one shown) */
  tabs: OpenDoc[]
  onActivate: (path: string) => void
  onCloseTab: (path: string) => void
  /** remember where the reader got to in a file */
  onView: (path: string, patch: ViewState) => void
  /** bumps when a file was changed by the app (e.g. an AI edit) so the open file reloads */
  reloadKey: number
  wide: boolean
  onToggleWide: () => void
  /** open a cited file (and page) */
  onCite: (path: string, page?: number) => void
  questions: Chip[]
  onAddQuestion: (chip: Omit<Chip, 'id'>) => void
  onRemoveQuestion: (id: string) => void
  onSendQuestions: () => void
  /** the company being researched, for labelling a peer's tabs */
  home?: string | null
}

export function Viewer({
  doc, tabs, onActivate, onCloseTab, onView, reloadKey, wide, onToggleWide, onCite,
  questions, onAddQuestion, onRemoveQuestion, onSendQuestions, home,
}: Props) {
  const kind = doc ? fileKind(doc.path) : null
  const isText = kind === 'markdown' || kind === 'text'
  const wrapRef = useRef<HTMLDivElement>(null)
  const bodyRef = useRef<HTMLDivElement>(null)
  const text = useTextDocument(doc, isText, reloadKey, bodyRef)
  const ask = useSelectionQuestion({ path: doc?.path ?? null, isPdf: kind === 'pdf', content: text.content, wrapRef, bodyRef })

  const tray = (
    <QuestionTray
      draft={ask.draft}
      questions={questions}
      onAdd={(passage, question) => {
        onAddQuestion({ ...passage, question })
        ask.cancelDraft()
      }}
      onCancelDraft={ask.cancelDraft}
      onRemove={onRemoveQuestion}
      onSend={onSendQuestions}
    />
  )

  if (!doc) {
    return (
      <div className="viewer">
        <div className="panel-head"><span className="head-title">Document</span></div>
        <div className="empty center">
          <p style={{ color: 'var(--text-2)', fontWeight: 600, marginBottom: 4 }}>Nothing open</p>
          <p>Open a file from the left. Select text in it and choose “Ask AI” to note a question about that passage.</p>
        </div>
        {tray}
      </div>
    )
  }

  const name = doc.path.split('/').pop()
  return (
    <div className={`viewer ${wide ? 'wide' : ''}`} ref={wrapRef}>
      <TabStrip tabs={tabs} active={doc.path} onActivate={onActivate} onClose={onCloseTab} home={home} />
      <DocHeader
        path={doc.path}
        canReload={isText}
        onReload={text.reload}
        onClose={() => onCloseTab(doc.path)}
        wide={wide}
        onToggleWide={onToggleWide}
      />
      {kind === 'pdf' && (
        <div className="pdf-body" ref={bodyRef} onMouseUp={ask.onMouseUp} onScrollCapture={ask.hidePopup}>
          <Suspense fallback={<div className="muted pad">Loading viewer…</div>}>
            <PdfViewer
              key={doc.path}
              url={api.rawUrl(doc.path)}
              page={doc.page}
              nonce={doc.nonce}
              offset={doc.offset}
              initialZoom={doc.zoom}
              onView={(patch) => onView(doc.path, patch)}
            />
          </Suspense>
        </div>
      )}
      {isText && (
        <div
          className="doc-body"
          ref={bodyRef}
          onMouseUp={ask.onMouseUp}
          onScroll={(e) => {
            ask.hidePopup()
            if (text.ready) onView(doc.path, { scroll: e.currentTarget.scrollTop })
          }}
        >
          <div className="doc-inner">
            {text.loading && <div className="muted pad">Loading…</div>}
            {text.error && <div className="error-box">{text.error}</div>}
            {!text.loading && !text.error && kind === 'markdown' && <Markdown text={text.content} citations onCite={onCite} />}
            {!text.loading && !text.error && kind === 'text' && <pre className="plain">{text.content}</pre>}
          </div>
        </div>
      )}
      {kind === 'other' && (
        <div className="empty center">
          <p>No preview for this file type.</p>
          <a href={api.rawUrl(doc.path)} target="_blank" rel="noreferrer">Download {name}</a>
        </div>
      )}
      {tray}
      {ask.popup && (
        <button className="selection-popup" style={{ left: ask.popup.x, top: ask.popup.y }} onMouseDown={(e) => e.preventDefault()} onClick={ask.startQuestion}>
          <MessageSquareQuote size={14} /> Ask AI
        </button>
      )}
    </div>
  )
}
