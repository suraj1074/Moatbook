import { Suspense, lazy, useRef } from 'react'
import { api } from '../api'
import { useTextDocument } from '../hooks/useTextDocument'
import { fileKind } from '../lib/paths'
import type { ViewState } from '../lib/tabs'
import type { OpenDoc } from '../types'
import { DocHeader } from './DocHeader'
import { Markdown } from './Markdown'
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
  /** open a cited file (and page) */
  onCite: (path: string, page?: number) => void
  /** bumps when a file was changed by the app (e.g. an AI edit) so the open file reloads */
  reloadKey: number
  /** the chat is hidden to give the document the whole width */
  wide: boolean
  onToggleWide: () => void
}

export function Viewer({ doc, tabs, onActivate, onCloseTab, onView, onCite, reloadKey, wide, onToggleWide }: Props) {
  const kind = doc ? fileKind(doc.path) : null
  const isText = kind === 'markdown' || kind === 'text'
  const bodyRef = useRef<HTMLDivElement>(null)
  const text = useTextDocument(doc, isText, reloadKey, bodyRef)

  if (!doc) {
    return (
      <div className="viewer">
        <div className="panel-head"><span className="head-title">Document</span></div>
        <div className="empty center">
          <p style={{ color: 'var(--text-2)', fontWeight: 600, marginBottom: 4 }}>Nothing open</p>
          <p>Open a file from the left.</p>
        </div>
      </div>
    )
  }

  const name = doc.path.split('/').pop()
  return (
    <div className={`viewer ${wide ? 'wide' : ''}`}>
      <TabStrip tabs={tabs} active={doc.path} onActivate={onActivate} onClose={onCloseTab} />
      <DocHeader
        path={doc.path}
        canReload={isText}
        onReload={text.reload}
        onClose={() => onCloseTab(doc.path)}
        wide={wide}
        onToggleWide={onToggleWide}
      />
      {kind === 'pdf' && (
        <div className="pdf-body">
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
        <div className="doc-body" ref={bodyRef} onScroll={(e) => text.ready && onView(doc.path, { scroll: e.currentTarget.scrollTop })}>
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
    </div>
  )
}
