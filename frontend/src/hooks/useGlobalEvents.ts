import { useEffect, useRef } from 'react'

interface Handlers {
  /** the window got focus again: files may have changed on disk */
  onFocus: () => void
  /** Ctrl/Cmd+K (no shortcut when absent) */
  onAddCompany?: () => void
  /** Ctrl/Cmd+B */
  onToggleSide: () => void
}

/** Window-level behaviour: refresh on focus, keyboard shortcuts, and no navigating away when a file is dropped outside a folder. */
export function useGlobalEvents(handlers: Handlers) {
  const latest = useRef(handlers)
  latest.current = handlers

  useEffect(() => {
    const onFocus = () => latest.current.onFocus()
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey)) return
      const key = e.key.toLowerCase()
      if (key === 'k' && latest.current.onAddCompany) {
        e.preventDefault()
        latest.current.onAddCompany()
      } else if (key === 'b') {
        e.preventDefault()
        latest.current.onToggleSide()
      }
    }
    const stop = (e: DragEvent) => e.preventDefault()
    window.addEventListener('focus', onFocus)
    window.addEventListener('keydown', onKey)
    window.addEventListener('dragover', stop)
    window.addEventListener('drop', stop)
    return () => {
      window.removeEventListener('focus', onFocus)
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('dragover', stop)
      window.removeEventListener('drop', stop)
    }
  }, [])
}
