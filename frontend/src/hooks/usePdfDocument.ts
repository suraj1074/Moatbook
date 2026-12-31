import * as pdfjs from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import type { PDFDocumentProxy } from 'pdfjs-dist'
import { useEffect, useState } from 'react'

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

export interface PageSize {
  w: number
  h: number
}

/** Load a PDF. `base` is the size of its first page at scale 1, used to lay out every page before it is drawn. */
export function usePdfDocument(url: string) {
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [base, setBase] = useState<PageSize | null>(null)

  useEffect(() => {
    setDoc(null)
    setError(null)
    setBase(null)
    const task = pdfjs.getDocument({ url })
    let cancelled = false
    task.promise
      .then(async (d) => {
        const first = await d.getPage(1)
        const viewport = first.getViewport({ scale: 1 })
        if (cancelled) return
        setBase({ w: viewport.width, h: viewport.height })
        setDoc(d)
      })
      .catch((e: Error) => !cancelled && setError(e.message || 'Could not open this PDF'))
    return () => {
      cancelled = true
      void task.destroy()
    }
  }, [url])

  return { doc, base, error }
}
