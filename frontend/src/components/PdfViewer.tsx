import { Minus, Plus } from 'lucide-react'
import * as pdfjs from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import type { PDFDocumentProxy } from 'pdfjs-dist'
import 'pdfjs-dist/web/pdf_viewer.css'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { KeyboardEvent, RefObject } from 'react'

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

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
const GAP = 12

export default function PdfViewer({ url, page, nonce, initialZoom, onView }: Props) {
  const scrollRef = useRef<HTMLDivElement>(null)
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [base, setBase] = useState<{ w: number; h: number } | null>(null)
  const [width, setWidth] = useState(0)
  const [zoom, setZoom] = useState(initialZoom ?? 1)
  const [current, setCurrent] = useState(1)
  const [goto, setGoto] = useState('')
  const currentRef = useRef(1)

  // Load the document.
  useEffect(() => {
    setDoc(null)
    setError(null)
    setBase(null)
    const task = pdfjs.getDocument({ url })
    let cancelled = false
    task.promise
      .then(async (d) => {
        const first = await d.getPage(1)
        const vp = first.getViewport({ scale: 1 })
        if (cancelled) return
        setBase({ w: vp.width, h: vp.height })
        setDoc(d)
      })
      .catch((e: Error) => !cancelled && setError(e.message || 'Could not open this PDF'))
    return () => {
      cancelled = true
      void task.destroy()
    }
  }, [url])

  // Fit to the panel width.
  useLayoutEffect(() => {
    const el = scrollRef.current
    if (!el) return
    const ro = new ResizeObserver(() => setWidth(el.clientWidth))
    ro.observe(el)
    setWidth(el.clientWidth)
    return () => ro.disconnect()
  }, [])

  const scale = base && width ? Math.max(((width - 24) / base.w) * zoom, 0.1) : 0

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

  const onScroll = () => {
    const el = scrollRef.current
    if (!el) return
    const probe = el.scrollTop + el.clientHeight / 3
    const pages = el.querySelectorAll<HTMLElement>('[data-page-number]')
    for (const p of pages) {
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
    const n = Math.min(Math.max(parseInt(goto, 10) || 1, 1), doc.numPages)
    scrollToPage(n)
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
        <button className="icon-btn" title="Zoom out" onClick={() => setZoom((z) => Math.max(MIN_ZOOM, +(z - 0.15).toFixed(2)))}>
          <Minus size={14} />
        </button>
        <button className="zoom-pct" title="Fit width" onClick={() => setZoom(1)}>{Math.round(zoom * 100)}%</button>
        <button className="icon-btn" title="Zoom in" onClick={() => setZoom((z) => Math.min(MAX_ZOOM, +(z + 0.15).toFixed(2)))}>
          <Plus size={14} />
        </button>
      </div>
      <div className="pdf-scroll" ref={scrollRef} onScroll={onScroll}>
        {error && <div className="error-box">Could not open this PDF: {error}</div>}
        {!error && !doc && <div className="muted pad">Loading…</div>}
        {doc && base && scale > 0 &&
          Array.from({ length: doc.numPages }, (_, i) => (
            <PageView key={i + 1} doc={doc} n={i + 1} scale={scale} base={base} rootRef={scrollRef} />
          ))}
      </div>
    </div>
  )
}

interface PageProps {
  doc: PDFDocumentProxy
  n: number
  scale: number
  base: { w: number; h: number }
  rootRef: RefObject<HTMLDivElement>
}

function PageView({ doc, n, scale, base, rootRef }: PageProps) {
  const holder = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const textDiv = useRef<HTMLDivElement>(null)
  const [visible, setVisible] = useState(false)
  const [rendered, setRendered] = useState<{ w: number; h: number; scale: number } | null>(null)

  useEffect(() => {
    const el = holder.current
    if (!el) return
    const io = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), {
      root: rootRef.current,
      rootMargin: '1500px 0px',
    })
    io.observe(el)
    return () => io.disconnect()
  }, [rootRef])

  // Draw only pages near the viewport; release the others so a 400-page report stays light.
  useEffect(() => {
    const cv = canvas.current
    const tl = textDiv.current
    if (!cv || !tl) return
    if (!visible) {
      cv.width = 0
      cv.height = 0
      tl.replaceChildren()
      return
    }
    let cancelled = false
    let renderTask: ReturnType<Awaited<ReturnType<PDFDocumentProxy['getPage']>>['render']> | null = null
    let textLayer: pdfjs.TextLayer | null = null
    ;(async () => {
      const pg = await doc.getPage(n)
      if (cancelled) return
      const viewport = pg.getViewport({ scale })
      const dpr = window.devicePixelRatio || 1
      cv.width = Math.floor(viewport.width * dpr)
      cv.height = Math.floor(viewport.height * dpr)
      cv.style.width = `${viewport.width}px`
      cv.style.height = `${viewport.height}px`
      setRendered({ w: viewport.width, h: viewport.height, scale })
      const ctx = cv.getContext('2d')
      if (!ctx) return
      renderTask = pg.render({ canvasContext: ctx, viewport, transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : undefined })
      await renderTask.promise
      if (cancelled) return
      tl.replaceChildren()
      textLayer = new pdfjs.TextLayer({ textContentSource: pg.streamTextContent(), container: tl, viewport })
      await textLayer.render()
    })().catch(() => undefined) // cancelled renders reject; nothing to show
    return () => {
      cancelled = true
      renderTask?.cancel()
      textLayer?.cancel()
    }
  }, [visible, doc, n, scale])

  const dims = rendered && rendered.scale === scale ? rendered : { w: base.w * scale, h: base.h * scale }
  return (
    <div
      ref={holder}
      className="pdf-page"
      data-page-number={n}
      style={{ width: dims.w, height: dims.h, ['--scale-factor' as string]: scale, ['--total-scale-factor' as string]: scale }}
    >
      <canvas ref={canvas} />
      <div ref={textDiv} className="textLayer" />
    </div>
  )
}
