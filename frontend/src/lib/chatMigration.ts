import { api } from '../api'
import type { ChatMessage } from '../types'

const OLD_KEY = 'chats.v1'
const KEPT_KEY = 'chats.v1.imported'

/** Chats used to live in this browser. Copy them into the workspace once, then keep the browser copy under another name. */
export async function importBrowserChats(): Promise<number> {
  const raw = localStorage.getItem(OLD_KEY)
  if (!raw) return 0
  let old: Record<string, ChatMessage[]>
  try {
    old = JSON.parse(raw)
  } catch {
    return 0
  }
  let imported = 0
  for (const [key, messages] of Object.entries(old)) {
    if (!Array.isArray(messages) || messages.length === 0) continue
    const clean = messages.map((m) => ({ ...m, streaming: false }))
    await api.createChat(key, 'Earlier conversation', clean)
    imported += 1
  }
  localStorage.setItem(KEPT_KEY, raw)
  localStorage.removeItem(OLD_KEY)
  return imported
}

let once: Promise<number> | null = null
/** Runs the import a single time per page load; every caller waits for the same run. */
export function importOnce(): Promise<number> {
  once ??= importBrowserChats().catch(() => 0)
  return once
}
