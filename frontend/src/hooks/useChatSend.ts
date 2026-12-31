import { api, streamChat } from '../api'
import { applyChatEvent, forSaving, uid } from '../lib/chatState'
import { titleFor } from '../lib/chatTitle'
import type { ChatMessage, Chip } from '../types'
import { draftId, isDraft } from './useChatList'
import type { ChatList } from './useChatList'
import type { ChatStore } from './useChatStore'

/** The most recent messages sent with a question; earlier ones are dropped (the backend has its own limit as well). */
const MAX_HISTORY = 30

export interface SendOptions {
  /** start a chat of its own instead of continuing the open one */
  newChat?: boolean
  /** passages quoted from documents, each with its question */
  chips?: Chip[]
  /** called when the message is accepted (not refused because the chat is busy) */
  onAccepted?: () => void
  onRefused?: () => void
}

interface Options {
  stock: string | null
  openFile: string | null
  model: string
  store: ChatStore
  chats: ChatList
  /** the AI created or changed files (the sidebar should list them) */
  onFilesChanged: () => void
  /** the AI edited a file; `open` says whether its tab should be added */
  onFileEdited: (path: string, open: boolean) => void
}

const QUOTE_ONLY_TEXT = { one: 'Answer my question about the quoted passage.', many: 'Answer each of my questions about the quoted passages.' }

/** Sending a message: the chat is saved, the reply is streamed into it, and the chat is saved again. */
export function useChatSend({ stock, openFile, model, store, chats, onFilesChanged, onFileEdited }: Options) {
  /** A chat is created in the workspace when its first message is sent. */
  const createSavedChat = async (key: string, draft: string, title: string): Promise<string> => {
    try {
      const created = await api.createChat(key, title)
      delete store.messages.current[draft]
      store.messages.current[created.id] = []
      chats.setActive(key, created.id)
      chats.addChat(key, { id: created.id, title: created.title, created: created.created, updated: created.updated, count: 0 })
      chats.setNotice(null)
      return created.id
    } catch (e) {
      chats.setNotice(`This chat could not be saved to the workspace (${(e as Error).message}). It works, but will be lost on reload.`)
      return draft
    }
  }

  const request = (history: ChatMessage[]) => ({
    messages: history.map((m) => ({ role: m.role, text: m.text, chips: (m.chips ?? []).map(({ id: _id, ...c }) => c) })),
    context: { stock, open_file: openFile },
    model,
  })

  /** Stream the reply into the assistant message, as it arrives. */
  const readReply = async (chatId: string, replyId: string, history: ChatMessage[], signal: AbortSignal) => {
    let edits = 0
    for await (const ev of streamChat(request(history), signal)) {
      store.patchMessage(chatId, replyId, (m) => applyChatEvent(m, ev))
      if (ev.type === 'files_changed') onFilesChanged()
      // The first edit of a reply (or a first-look report) gets a tab, without pulling you off the page you are reading.
      if (ev.type === 'file_edited') onFileEdited(ev.path, edits++ === 0 || ev.path.includes('/research/first-look'))
    }
  }

  const save = async (key: string, chatId: string) => {
    try {
      await api.saveChat(key, chatId, { messages: forSaving(store.messages.current[chatId] ?? []) })
      await chats.refreshList(key)
    } catch (e) {
      chats.setNotice(`This chat could not be saved (${(e as Error).message}).`)
    }
  }

  return async (text: string, opts: SendOptions = {}) => {
    const chips = opts.chips ?? []
    text = text.trim()
    if (!text && chips.length === 0) return
    const key = chats.key
    let chatId = opts.newChat ? draftId(key) : chats.activeId
    if (store.busyIds.has(chatId)) {
      opts.onRefused?.()
      return
    }
    opts.onAccepted?.()

    const userMsg: ChatMessage = { id: uid(), role: 'user', text: text || (chips.length > 1 ? QUOTE_ONLY_TEXT.many : QUOTE_ONLY_TEXT.one), chips }
    const reply: ChatMessage = { id: uid(), role: 'assistant', text: '', steps: [], streaming: true, startedAt: Date.now(), lastEventAt: Date.now() }
    const prior = opts.newChat ? [] : (store.messages.current[chatId] ?? [])
    if (isDraft(chatId)) chatId = await createSavedChat(key, chatId, titleFor(text || chips[0]?.question || userMsg.text))

    store.mutate(chatId, () => [...prior, userMsg, reply])
    if (!isDraft(chatId)) void api.saveChat(key, chatId, { messages: forSaving([...prior, userMsg]) }).catch(() => undefined)
    store.setBusy(chatId, true)
    const ctrl = new AbortController()
    store.aborts.current[chatId] = ctrl
    try {
      await readReply(chatId, reply.id, [...prior, userMsg].slice(-MAX_HISTORY), ctrl.signal)
    } catch (e) {
      if ((e as Error).name !== 'AbortError') {
        store.patchMessage(chatId, reply.id, (m) => ({ ...m, error: (e as Error).message || 'Request failed' }))
      }
    } finally {
      store.patchMessage(chatId, reply.id, (m) => ({ ...m, streaming: false }))
      store.setBusy(chatId, false)
      delete store.aborts.current[chatId]
      if (!isDraft(chatId)) await save(key, chatId)
    }
  }
}
