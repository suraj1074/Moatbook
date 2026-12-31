import { Minus, Plus } from 'lucide-react'
import 'pdfjs-dist/web/pdf_viewer.css'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { usePdfDocument } from '../hooks/usePdfDocument'
import { PdfPage } from './PdfPage'

interface Props {
  url: string
  /** page to scroll to when the document opens or `nonce` changes */
  page?: number
  nonce: number
  /** zoom to start with (a tab that was left zoomed) */
  initialZoom?: number
  /** reports the page and zoom the reader has reached, so a tab can be reopened there */
  onView?: (patch: { page?: number; zoom?: number }) => void
}

const MIN_ZOOM = 0.5
const MAX_ZOOM = 3
const ZOOM_STEP = 0.15
const GAP = 12
/** Horizontal room kept free around the pages when fitting to the width. */
const SIDE_PADDING = 24

export default function PdfViewer({ url, page, nonce, initialZoom, onView }: Props) {
  const scrollRef = useRef<HTMLDivElement>(null)
  const { doc, base, error } = usePdfDocument(url)
  const [width, setWidth] = useState(0)
  const [zoom, setZoom] = useState(initialZoom ?? 1)
  const [current, setCurrent] = useState(1)
  const [goto, setGoto] = useState('')
  const currentRef = useRef(1)

  // Fit to the panel width.
  useLayoutEffect(() => {
    const el = scrollRef.current
    if (!el) return
    const ro = new ResizeObserver(() => setWidth(el.clientWidth))
    ro.observe(el)
    setWidth(el.clientWidth)
    return () => ro.disconnect()
  }, [])

  const scale = base && width ? Math.max(((width - SIDE_PADDING) / base.w) * zoom, 0.1) : 0

  const scrollToPage = (n: number) => {
    const el = scrollRef.current?.querySelector<HTMLElement>(`[data-page-number="${n}"]`)
    if (el && scrollRef.current) scrollRef.current.scrollTop = el.offsetTop - GAP
  }

  // Jump to the requested page (citation click, reopen) once the layout exists.
  useEffect(() => {
    if (!doc || !scale) return
    const id = requestAnimationFrame(() => scrollToPage(Math.min(Math.max(page ?? 1, 1), doc.numPages)))
    return () => cancelAnimationFrame(id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [doc, page, nonce, scale > 0])

  useEffect(() => {
    if (zoom !== (initialZoom ?? 1)) onView?.({ zoom })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [zoom])

  // Keep the position when zooming.
  const prevScale = useRef(0)
  useEffect(() => {
    if (prevScale.current && scale && prevScale.current !== scale) {
      requestAnimationFrame(() => scrollToPage(currentRef.current))
    }
    prevScale.current = scale
  }, [scale])

  // The page nearest the top of the view is the current one.
  const onScroll = () => {
    const el = scrollRef.current
    if (!el) return
    const probe = el.scrollTop + el.clientHeight / 3
    for (const p of el.querySelectorAll<HTMLElement>('[data-page-number]')) {
      if (p.offsetTop + p.offsetHeight >= probe) {
        const n = Number(p.dataset.pageNumber)
        if (n !== currentRef.current) {
          currentRef.current = n
          setCurrent(n)
          onView?.({ page: n })
        }
        return
      }
    }
  }

  const jump = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== 'Enter' || !doc) return
    scrollToPage(Math.min(Math.max(parseInt(goto, 10) || 1, 1), doc.numPages))
    setGoto('')
  }

  return (
    <div className="pdf-wrap">
      <div className="pdf-toolbar">
        <input
          className="page-input"
          value={goto}
          placeholder={String(current)}
          onChange={(e) => setGoto(e.target.value.replace(/\D/g, ''))}
          onKeyDown={jump}
          title="Go to page"
        />
        <span>/ {doc?.numPages ?? '…'}</span>
        <span className="spacer" />
        <button className="icon-btn" title="Zoom out" onClick={() => setZoom((z) => Math.max(MIN_ZOOM, +(z - ZOOM_STEP).toFixed(2)))}>
          <Minus size={14} />
        </button>
        <button className="zoom-pct" title="Fit width" onClick={() => setZoom(1)}>{Math.round(zoom * 100)}%</button>
        <button className="icon-btn" title="Zoom in" onClick={() => setZoom((z) => Math.min(MAX_ZOOM, +(z + ZOOM_STEP).toFixed(2)))}>
          <Plus size={14} />
        </button>
      </div>
      <div className="pdf-scroll" ref={scrollRef} onScroll={onScroll}>
        {error && <div className="error-box">Could not open this PDF: {error}</div>}
        {!error && !doc && <div className="muted pad">Loading…</div>}
        {doc && base && scale > 0 &&
          Array.from({ length: doc.numPages }, (_, i) => (
            <PdfPage key={i + 1} doc={doc} n={i + 1} scale={scale} base={base} rootRef={scrollRef} />
          ))}
      </div>
    </div>
  )
}
