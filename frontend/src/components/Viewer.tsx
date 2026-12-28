import { Download, Maximize2, MessageSquareQuote, Minimize2, RefreshCw, X } from 'lucide-react'
import { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { fileKind, locateLines } from '../lib/lines'
import { tabLabels } from '../lib/tabs'
import type { ViewState } from '../lib/tabs'
import type { Chip, OpenDoc } from '../types'
import { Markdown } from './Markdown'
import { QuestionTray } from './QuestionTray'
import type { Passage } from './QuestionTray'

// pdf.js is large; load it only when a PDF is opened.
const PdfViewer = lazy(() => import('./PdfViewer'))

const pageOf = (node: Node): number | null => {
  const el = node instanceof Element ? node : node.parentElement
  const n = el?.closest('[data-page-number]')?.getAttribute('data-page-number')
  return n ? Number(n) : null
}

/** Text copied from a PDF text layer has a line break at the end of every line. */
const tidyPdfText = (t: string) => t.replace(/(\w)-\n(?=[a-z])/g, '$1').replace(/\s*\n\s*/g, ' ').trim()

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
}

interface Popup {
  x: number
  y: number
  text: string
  page?: number
  endPage?: number
}

export function Viewer({ doc, tabs, onActivate, onCloseTab, onView, reloadKey, wide, onToggleWide, onCite, questions, onAddQuestion, onRemoveQuestion, onSendQuestions }: Props) {
  const kind = doc ? fileKind(doc.path) : null
  const [content, setContent] = useState<string>('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [popup, setPopup] = useState<Popup | null>(null)
  /** the passage being asked about; kept apart from the popup because clicking the question box drops the text selection */
  const [draft, setDraft] = useState<Passage | null>(null)
  const wrapRef = useRef<HTMLDivElement>(null)
  const bodyRef = useRef<HTMLDivElement>(null)
  const path = doc?.path

  const load = useCallback(
    async (showSpinner: boolean) => {
      if (!path || (kind !== 'markdown' && kind !== 'text')) return
      if (showSpinner) setLoading(true)
      try {
        const res = await api.text(path)
        setContent((prev) => (prev === res.content ? prev : res.content))
        setError(null)
      } catch (e) {
        setError((e as Error).message)
      } finally {
        setLoading(false)
      }
    },
    [path, kind],
  )

  useEffect(() => {
    setPopup(null)
    setDraft(null)
    setContent('')
    setError(null)
    void load(true)
  }, [load])

  useEffect(() => {
    if (reloadKey > 0) void load(false)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reloadKey])

  // Pick up edits made outside the app (e.g. in your editor) when the window regains focus.
  useEffect(() => {
    const onFocus = () => void load(false)
    window.addEventListener('focus', onFocus)
    return () => window.removeEventListener('focus', onFocus)
  }, [load])

  // Put a text tab back where it was left once its content is in (and at the top for a file opened fresh).
  const restoredFor = useRef('')
  useEffect(() => {
    if (loading || error || !doc || (kind !== 'markdown' && kind !== 'text')) return
    const key = `${doc.path}:${doc.nonce}`
    if (restoredFor.current === key) return // a reload of the same tab keeps the reader's place
    const id = requestAnimationFrame(() => {
      restoredFor.current = key
      if (bodyRef.current) bodyRef.current.scrollTop = doc.scroll ?? 0
    })
    return () => cancelAnimationFrame(id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, error, doc?.path, doc?.nonce])

  // Hide the popup when the selection goes away.
  useEffect(() => {
    const onChange = () => {
      const sel = window.getSelection()
      if (!sel || sel.isCollapsed) setPopup(null)
    }
    document.addEventListener('selectionchange', onChange)
    return () => document.removeEventListener('selectionchange', onChange)
  }, [])

  const onMouseUp = () => {
    const sel = window.getSelection()
    if (!sel || sel.isCollapsed || !bodyRef.current || !wrapRef.current) return
    const range = sel.getRangeAt(0)
    if (!bodyRef.current.contains(range.commonAncestorContainer)) return
    const raw = sel.toString().trim()
    const text = kind === 'pdf' ? tidyPdfText(raw) : raw
    if (!text) return
    const startPage = kind === 'pdf' ? pageOf(range.startContainer) : null
    const endPage = kind === 'pdf' ? pageOf(range.endContainer) : null
    const r = range.getBoundingClientRect()
    const host = wrapRef.current.getBoundingClientRect()
    setPopup({
      x: Math.min(Math.max(r.left - host.left + r.width / 2, 70), host.width - 70),
      y: Math.max(r.top - host.top - 8, 36),
      text,
      page: startPage ?? undefined,
      endPage: endPage ?? undefined,
    })
  }

  const startQuestion = () => {
    if (!popup || !doc) return
    if (kind === 'pdf') {
      setDraft({ file: doc.path, text: popup.text.slice(0, 8000), page: popup.page ?? null, end_page: popup.endPage ?? null })
    } else {
      const lines = locateLines(content, popup.text)
      setDraft({ file: doc.path, text: popup.text.slice(0, 8000), start_line: lines?.start ?? null, end_line: lines?.end ?? null })
    }
    window.getSelection()?.removeAllRanges()
    setPopup(null)
  }

  const tray = (
    <QuestionTray
      draft={draft}
      questions={questions}
      onAdd={(passage, question) => {
        onAddQuestion({ ...passage, question })
        setDraft(null)
      }}
      onCancelDraft={() => setDraft(null)}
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
  const labels = tabLabels(tabs)
  return (
    <div className={`viewer ${wide ? 'wide' : ''}`} ref={wrapRef}>
      <div className="tabs" role="tablist">
        {tabs.map((t) => {
          const on = t.path === doc.path
          return (
            <div
              key={t.path}
              role="tab"
              aria-selected={on}
              tabIndex={0}
              className={`tab ${on ? 'on' : ''}`}
              title={t.path}
              onClick={() => onActivate(t.path)}
              onMouseDown={(e) => e.button === 1 && e.preventDefault()}
              onAuxClick={(e) => {
                if (e.button === 1) {
                  e.preventDefault()
                  onCloseTab(t.path)
                }
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault()
                  onActivate(t.path)
                }
              }}
            >
              <span className="tab-name">{labels[t.path]}</span>
              <button
                className="tab-x"
                aria-label={`Close ${labels[t.path]}`}
                onClick={(e) => {
                  e.stopPropagation()
                  onCloseTab(t.path)
                }}
              >
                <X size={12} />
              </button>
            </div>
          )
        })}
      </div>
      <div className="panel-head">
        <span className="doc-meta">
          <span className="doc-title" title={doc.path}>{name}</span>
          <span className="doc-path">{doc.path.split('/').slice(1, -1).join(' / ')}</span>
        </span>
        <span className="spacer" />
        <button className="icon-btn" title={wide ? 'Show the chat again' : 'Widen: hide the chat to see wide tables'} onClick={onToggleWide}>
          {wide ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
        </button>
        {(kind === 'markdown' || kind === 'text') && (
          <button className="icon-btn" title="Reload from disk" onClick={() => void load(true)}>
            <RefreshCw size={14} />
          </button>
        )}
        <a className="icon-btn" title="Open raw file" href={api.rawUrl(doc.path)} target="_blank" rel="noreferrer">
          <Download size={14} />
        </a>
        <button className="icon-btn" title="Close tab" onClick={() => onCloseTab(doc.path)}>
          <X size={15} />
        </button>
      </div>

      {kind === 'pdf' && (
        <div className="pdf-body" ref={bodyRef} onMouseUp={onMouseUp} onScrollCapture={() => setPopup(null)}>
          <Suspense fallback={<div className="muted pad">Loading viewer…</div>}>
            <PdfViewer
              key={doc.path}
              url={api.rawUrl(doc.path)}
              page={doc.page}
              nonce={doc.nonce}
              initialZoom={doc.zoom}
              onView={(patch) => onView(doc.path, patch)}
            />
          </Suspense>
        </div>
      )}

      {(kind === 'markdown' || kind === 'text') && (
        <div className="doc-body" ref={bodyRef} onMouseUp={onMouseUp}
          onScroll={(e) => {
            setPopup(null)
            onView(doc.path, { scroll: e.currentTarget.scrollTop })
          }}
        >
          <div className="doc-inner">
            {loading && <div className="muted pad">Loading…</div>}
            {error && <div className="error-box">{error}</div>}
            {!loading && !error && kind === 'markdown' && <Markdown text={content} citations onCite={onCite} />}
            {!loading && !error && kind === 'text' && <pre className="plain">{content}</pre>}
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

      {popup && (
        <button
          className="selection-popup"
          style={{ left: popup.x, top: popup.y }}
          onMouseDown={(e) => e.preventDefault()}
          onClick={startQuestion}
        >
          <MessageSquareQuote size={14} /> Ask AI
        </button>
      )}
    </div>
  )
}
