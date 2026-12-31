import { useEffect, useState } from 'react'
import type { RefObject } from 'react'
import { MAX_QUOTE_CHARS } from '../lib/limits'
import { locateLines } from '../lib/locate'
import type { Passage } from '../types'

export interface Popup {
  x: number
  y: number
  text: string
  page?: number
  endPage?: number
}

const pageOf = (node: Node): number | null => {
  const el = node instanceof Element ? node : node.parentElement
  const n = el?.closest('[data-page-number]')?.getAttribute('data-page-number')
  return n ? Number(n) : null
}

/** Text copied from a PDF text layer has a line break at the end of every line. */
const tidyPdfText = (t: string) => t.replace(/(\w)-\n(?=[a-z])/g, '$1').replace(/\s*\n\s*/g, ' ').trim()

interface Options {
  /** path of the open file, or null when none is open */
  path: string | null
  isPdf: boolean
  /** the text of the open text file (to find the line numbers of a selection) */
  content: string
  wrapRef: RefObject<HTMLDivElement>
  bodyRef: RefObject<HTMLDivElement>
}

/**
 * Selecting text in a document shows an "Ask AI" button; choosing it starts a question about that passage (the draft).
 * The draft is kept apart from the popup because clicking the question box drops the text selection.
 */
export function useSelectionQuestion({ path, isPdf, content, wrapRef, bodyRef }: Options) {
  const [popup, setPopup] = useState<Popup | null>(null)
  const [draft, setDraft] = useState<Passage | null>(null)

  // A different file: forget the selection and the draft.
  useEffect(() => {
    setPopup(null)
    setDraft(null)
  }, [path])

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
    const text = isPdf ? tidyPdfText(raw) : raw
    if (!text) return
    const r = range.getBoundingClientRect()
    const host = wrapRef.current.getBoundingClientRect()
    setPopup({
      x: Math.min(Math.max(r.left - host.left + r.width / 2, 70), host.width - 70),
      y: Math.max(r.top - host.top - 8, 36),
      text,
      page: (isPdf ? pageOf(range.startContainer) : null) ?? undefined,
      endPage: (isPdf ? pageOf(range.endContainer) : null) ?? undefined,
    })
  }

  const startQuestion = () => {
    if (!popup || !path) return
    const text = popup.text.slice(0, MAX_QUOTE_CHARS)
    if (isPdf) {
      setDraft({ file: path, text, page: popup.page ?? null, end_page: popup.endPage ?? null })
    } else {
      const lines = locateLines(content, popup.text)
      setDraft({ file: path, text, start_line: lines?.start ?? null, end_line: lines?.end ?? null })
    }
    window.getSelection()?.removeAllRanges()
    setPopup(null)
  }

  return { popup, draft, onMouseUp, hidePopup: () => setPopup(null), startQuestion, cancelDraft: () => setDraft(null) }
}
