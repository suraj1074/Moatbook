import { useCallback, useEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import { api } from '../api'
import type { OpenDoc } from '../types'

/**
 * The text of the open markdown or text file. It reloads when the window regains focus (an edit made elsewhere) and
 * puts a tab back at the scroll position where it was left.
 */
export function useTextDocument(doc: OpenDoc | null, isText: boolean, bodyRef: RefObject<HTMLDivElement>) {
  const [content, setContent] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const path = doc?.path

  const load = useCallback(
    async (showSpinner: boolean) => {
      if (!path || !isText) return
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
    [path, isText],
  )

  // A different file: start again.
  useEffect(() => {
    setContent('')
    setError(null)
    void load(true)
  }, [load])

  useEffect(() => {
    const onFocus = () => void load(false)
    window.addEventListener('focus', onFocus)
    return () => window.removeEventListener('focus', onFocus)
  }, [load])

  // Put a text tab back where it was left once its content is in (and at the top for a file opened fresh).
  const restoredFor = useRef('')
  useEffect(() => {
    if (loading || error || !doc || !isText) return
    const key = `${doc.path}:${doc.nonce}`
    if (restoredFor.current === key) return // a reload of the same tab keeps the reader's place
    const id = requestAnimationFrame(() => {
      restoredFor.current = key
      if (bodyRef.current) bodyRef.current.scrollTop = doc.scroll ?? 0
    })
    return () => cancelAnimationFrame(id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, error, doc?.path, doc?.nonce])

  return { content, error, loading, reload: () => void load(true) }
}
