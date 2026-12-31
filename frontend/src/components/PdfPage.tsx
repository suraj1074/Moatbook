import * as pdfjs from 'pdfjs-dist'
import type { PDFDocumentProxy } from 'pdfjs-dist'
import { useEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import type { PageSize } from '../hooks/usePdfDocument'

/** How far outside the visible area pages are still drawn, so scrolling does not show blank pages. */
const DRAW_MARGIN = '1500px 0px'

interface Props {
  doc: PDFDocumentProxy
  n: number
  scale: number
  base: PageSize
  rootRef: RefObject<HTMLDivElement>
}

/** One page: a canvas with the picture and a text layer on top, so text can be selected. */
export function PdfPage({ doc, n, scale, base, rootRef }: Props) {
  const holder = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const textDiv = useRef<HTMLDivElement>(null)
  const [visible, setVisible] = useState(false)
  const [rendered, setRendered] = useState<{ w: number; h: number; scale: number } | null>(null)

  useEffect(() => {
    const el = holder.current
    if (!el) return
    const io = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), { root: rootRef.current, rootMargin: DRAW_MARGIN })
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
