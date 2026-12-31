import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import type { ChatMeta } from '../types'
import type { ChatStore } from './useChatStore'

/** Chats not tied to a company are kept under this name. */
export const GENERAL = '_general'
const ACTIVE_KEY = 'activeChat.v1'

/** A chat that has not been started yet has no file in the workspace; it is named after its company. */
export const draftId = (key: string) => `draft:${key}`
export const isDraft = (id: string) => id.startsWith('draft:')

function loadActive(): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(ACTIVE_KEY) ?? '{}')
  } catch {
    return {}
  }
}

/** The saved chats of the active company, which one is open, and opening, starting, renaming and deleting them. */
export function useChatList(stock: string | null, store: ChatStore) {
  const key = stock ?? GENERAL
  const { messages, aborts, refresh } = store
  const [lists, setLists] = useState<Record<string, ChatMeta[]>>({})
  const [activeByKey, setActiveByKey] = useState<Record<string, string>>(loadActive)
  const [notice, setNotice] = useState<string | null>(null)
  const activeRef = useRef(activeByKey)
  activeRef.current = activeByKey

  const activeId = activeByKey[key] ?? draftId(key)
  const list = lists[key] ?? []

  const setActive = useCallback((k: string, id: string) => setActiveByKey((prev) => ({ ...prev, [k]: id })), [])

  const refreshList = useCallback(async (k: string) => {
    const { chats } = await api.listChats(k)
    setLists((prev) => ({ ...prev, [k]: chats }))
    return chats
  }, [])

  /** show a chat that was just created in the workspace at the top of the list */
  const addChat = useCallback((k: string, meta: ChatMeta) => setLists((prev) => ({ ...prev, [k]: [meta, ...(prev[k] ?? [])] })), [])

  const loadChat = useCallback(
    async (k: string, id: string) => {
      if (messages.current[id]) return
      const chat = await api.getChat(k, id)
      messages.current[id] = chat.messages.map((m) => ({ ...m, streaming: false }))
      refresh()
    },
    [messages, refresh],
  )

  useEffect(() => {
    localStorage.setItem(ACTIVE_KEY, JSON.stringify(activeByKey))
  }, [activeByKey])

  // When the company changes: load its chat list and open the chat you were last in (or the newest one).
  useEffect(() => {
    let cancelled = false
    void (async () => {
      let chats: ChatMeta[]
      try {
        chats = await refreshList(key)
      } catch {
        return
      }
      if (cancelled) return
      const current = activeRef.current[key]
      const emptyDraft = current !== undefined && isDraft(current) && (messages.current[current]?.length ?? 0) === 0
      const keep = current !== undefined && ((isDraft(current) && !emptyDraft) || chats.some((c) => c.id === current))
      const pick = keep ? current : (chats[0]?.id ?? draftId(key))
      setActive(key, pick)
      if (!isDraft(pick)) {
        try {
          await loadChat(key, pick)
        } catch {
          setActive(key, draftId(key))
        }
      }
    })()
    return () => {
      cancelled = true
    }
  }, [key, refreshList, loadChat, setActive, messages])

  const newChat = () => {
    messages.current[draftId(key)] = []
    setActive(key, draftId(key))
    refresh()
  }

  const select = async (id: string) => {
    setActive(key, id)
    try {
      await loadChat(key, id)
    } catch (e) {
      setNotice(`Could not open that chat (${(e as Error).message}).`)
      await refreshList(key).catch(() => undefined)
    }
  }

  const rename = async (id: string, title: string) => {
    try {
      await api.saveChat(key, id, { title })
      await refreshList(key)
    } catch (e) {
      setNotice(`Could not rename the chat (${(e as Error).message}).`)
    }
  }

  const remove = async (id: string) => {
    const meta = list.find((c) => c.id === id)
    if (!window.confirm(`Delete the chat “${meta?.title ?? 'this chat'}”? Anything important should already be in the documents.`)) return
    try {
      await api.deleteChat(key, id)
      aborts.current[id]?.abort()
      delete messages.current[id]
      const chats = await refreshList(key)
      if (activeId === id) {
        const next = chats[0]?.id
        if (next) await select(next)
        else newChat()
      }
    } catch (e) {
      setNotice(`Could not delete the chat (${(e as Error).message}).`)
    }
  }

  return { key, list, activeId, setActive, refreshList, addChat, newChat, select, rename, remove, notice, setNotice }
}

export type ChatList = ReturnType<typeof useChatList>
