import * as pdfjs from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import type { PDFDocumentProxy } from 'pdfjs-dist'
import { useEffect, useState } from 'react'

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

export interface PageSize {
  w: number
  h: number
}

interface LoadedPdf {
  doc: PDFDocumentProxy
  base: PageSize
}

/** PDFs kept loaded after their tab is left, so coming back does not fetch and parse them again. */
const KEPT_PDFS = 3
const loadedPdfs = new Map<string, LoadedPdf>() // the first entry is the least recently used

function keep(url: string, pdf: LoadedPdf) {
  loadedPdfs.delete(url)
  loadedPdfs.set(url, pdf)
  while (loadedPdfs.size > KEPT_PDFS) {
    const [oldest, evicted] = loadedPdfs.entries().next().value as [string, LoadedPdf]
    loadedPdfs.delete(oldest)
    void evicted.doc.destroy()
  }
}

/** Drop a kept PDF, for example because the file was replaced by an upload. */
export function forgetPdf(url: string) {
  const pdf = loadedPdfs.get(url)
  if (!pdf) return
  loadedPdfs.delete(url)
  void pdf.doc.destroy()
}

/** Load a PDF. `base` is the size of its first page at scale 1, used to lay out every page before it is drawn. */
export function usePdfDocument(url: string) {
  const [pdf, setPdf] = useState<LoadedPdf | null>(() => loadedPdfs.get(url) ?? null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setError(null)
    const kept = loadedPdfs.get(url)
    if (kept) {
      keep(url, kept)
      setPdf(kept)
      return
    }
    setPdf(null)
    const task = pdfjs.getDocument({ url })
    let cancelled = false
    task.promise
      .then(async (doc) => {
        const first = await doc.getPage(1)
        const viewport = first.getViewport({ scale: 1 })
        if (cancelled) return
        const loaded = { doc, base: { w: viewport.width, h: viewport.height } }
        keep(url, loaded)
        setPdf(loaded)
      })
      .catch((e: Error) => !cancelled && setError(e.message || 'Could not open this PDF'))
    return () => {
      cancelled = true
      if (!loadedPdfs.has(url)) void task.destroy() // still loading (or failed): nothing worth keeping
    }
  }, [url])

  return { doc: pdf?.doc ?? null, base: pdf?.base ?? null, error }
}
