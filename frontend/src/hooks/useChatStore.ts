import { useCallback, useRef, useState } from 'react'
import type { ChatMessage } from '../types'

/**
 * The messages of every chat opened in this session, by chat id ("draft:<company>" for a chat not started yet), and
 * which chats are waiting for a reply. The messages are kept in a ref so a reply keeps filling its chat while you look
 * at another one.
 */
export function useChatStore() {
  const messages = useRef<Record<string, ChatMessage[]>>({})
  const aborts = useRef<Record<string, AbortController>>({})
  const [, rerender] = useState(0)
  const [busyIds, setBusyIds] = useState<Set<string>>(new Set())

  const refresh = useCallback(() => rerender((n) => n + 1), [])

  /** replace the messages of a chat with fn(its messages) */
  const mutate = useCallback(
    (chatId: string, fn: (m: ChatMessage[]) => ChatMessage[]) => {
      messages.current[chatId] = fn(messages.current[chatId] ?? [])
      refresh()
    },
    [refresh],
  )

  /** change one message of a chat, and note when it last changed (for the "no update for…" line) */
  const patchMessage = useCallback(
    (chatId: string, id: string, fn: (m: ChatMessage) => ChatMessage) =>
      mutate(chatId, (msgs) => msgs.map((m) => (m.id === id ? { ...fn(m), lastEventAt: Date.now() } : m))),
    [mutate],
  )

  const setBusy = useCallback((chatId: string, busy: boolean) => {
    setBusyIds((prev) => {
      const next = new Set(prev)
      if (busy) next.add(chatId)
      else next.delete(chatId)
      return next
    })
  }, [])

  return { messages, aborts, busyIds, refresh, mutate, patchMessage, setBusy }
}

export type ChatStore = ReturnType<typeof useChatStore>
