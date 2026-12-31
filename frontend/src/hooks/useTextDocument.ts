import { useCallback, useEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import { api } from '../api'
import type { OpenDoc } from '../types'

/** What was read from disk for one file: its text, or why it could not be read. */
interface Loaded {
  path: string
  content: string
  error: string | null
}

/**
 * The text of the open markdown or text file. It reloads when `reloadKey` changes (the app edited a file) and when the
 * window regains focus (an edit made elsewhere), and puts a tab back at the scroll position where it was left.
 *
 * What is shown always belongs to the open file: after switching files, `loading` is true until the new file's text
 * has arrived, so the old text is never shown (or scrolled) under the new file's name.
 */
export function useTextDocument(doc: OpenDoc | null, isText: boolean, reloadKey: number, bodyRef: RefObject<HTMLDivElement>) {
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const path = doc?.path
  const openPath = useRef(path)
  openPath.current = path

  const current = isText && loaded?.path === path ? loaded : null
  const loading = isText && current === null
  const ready = current !== null && current.error === null

  const load = useCallback(async () => {
    if (!path || !isText) return
    let next: Loaded
    try {
      next = { path, content: (await api.text(path)).content, error: null }
    } catch (e) {
      next = { path, content: '', error: (e as Error).message }
    }
    if (openPath.current !== path) return // another file was opened while this one was loading
    setLoaded((prev) => (prev && prev.path === path && prev.content === next.content && prev.error === next.error ? prev : next))
  }, [path, isText])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    if (reloadKey > 0) void load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reloadKey])

  useEffect(() => {
    window.addEventListener('focus', load)
    return () => window.removeEventListener('focus', load)
  }, [load])

  // Put a text tab back where it was left once its text is shown (and at the top for a file opened fresh).
  const restoredFor = useRef('')
  useEffect(() => {
    if (!ready || !doc) return
    const key = `${doc.path}:${doc.nonce}`
    if (restoredFor.current === key) return // a reload of the same tab keeps the reader's place
    const id = requestAnimationFrame(() => {
      restoredFor.current = key
      if (bodyRef.current) bodyRef.current.scrollTop = doc.scroll ?? 0
    })
    return () => cancelAnimationFrame(id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, doc?.path, doc?.nonce])

  return { content: current?.content ?? '', error: current?.error ?? null, loading, ready, reload: () => void load() }
}
