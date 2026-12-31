import { useCallback, useRef, useState } from 'react'

export interface Toast {
  id: number
  kind: 'info' | 'error'
  text: string
}

const SHOWN_MS = { info: 5000, error: 9000 }

/** Short messages shown in the corner; each disappears by itself. */
export function useToasts() {
  const [toasts, setToasts] = useState<Toast[]>([])
  const counter = useRef(0)
  const toast = useCallback((text: string, kind: Toast['kind'] = 'info') => {
    const id = ++counter.current
    setToasts((t) => [...t, { id, kind, text }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), SHOWN_MS[kind])
  }, [])
  return { toasts, toast }
}
