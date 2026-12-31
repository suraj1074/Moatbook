import type { ChatEvent, ChatMeta, ChatMessage, ModelInfo, TreeNode } from './types'

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') detail = body.detail
    } catch {
      /* not JSON */
    }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

export const api = {
  tree: () => fetch('/api/tree').then((r) => json<{ stocks: TreeNode[] }>(r)),

  models: () => fetch('/api/models').then((r) => json<{ default: string; models: ModelInfo[] }>(r)),

  searchCompanies: (q: string, signal?: AbortSignal) =>
    fetch(`/api/companies/search?q=${encodeURIComponent(q)}`, { signal }).then((r) =>
      json<{ available: boolean; results: { symbol: string; name: string; added: boolean }[] }>(r),
    ),

  createStock: (symbol: string, name?: string) =>
    fetch('/api/stocks', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ symbol, name }),
    }).then((r) => json<{ symbol: string; path: string; thesis: string }>(r)),

  health: () => fetch('/api/health').then((r) => json<{ ok: boolean; data_tools: string }>(r)),

  listChats: (key: string) => fetch(`/api/chats/${encodeURIComponent(key)}`).then((r) => json<{ chats: ChatMeta[] }>(r)),

  createChat: (key: string, title: string) =>
    fetch(`/api/chats/${encodeURIComponent(key)}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title }),
    }).then((r) => json<{ id: string; title: string; created: string; updated: string; messages: ChatMessage[] }>(r)),

  getChat: (key: string, id: string) =>
    fetch(`/api/chats/${encodeURIComponent(key)}/${id}`).then((r) => json<{ id: string; title: string; messages: ChatMessage[] }>(r)),

  saveChat: (key: string, id: string, body: { title?: string; messages?: ChatMessage[] }) =>
    fetch(`/api/chats/${encodeURIComponent(key)}/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }).then((r) => json<ChatMeta>(r)),

  deleteChat: (key: string, id: string) => fetch(`/api/chats/${encodeURIComponent(key)}/${id}`, { method: 'DELETE' }).then((r) => json<{ deleted: string }>(r)),

  text: (path: string) =>
    fetch(`/api/files/text?path=${encodeURIComponent(path)}`).then((r) =>
      json<{ path: string; content: string; truncated: boolean }>(r),
    ),

  rawUrl: (path: string) => `/api/files/raw?path=${encodeURIComponent(path)}`,

  promoteStock: (symbol: string) =>
    fetch(`/api/stocks/${encodeURIComponent(symbol)}/promote`, { method: 'POST' }).then((r) => json<{ symbol: string; path: string }>(r)),

  upload: (dir: string, files: File[]) => {
    const form = new FormData()
    form.append('dir', dir)
    files.forEach((f) => form.append('files', f))
    return fetch('/api/files/upload', { method: 'POST', body: form }).then((r) =>
      json<{ saved: string[]; errors: { name: string; error: string }[] }>(r),
    )
  },
}

/** POST /api/chat and yield the server-sent events as they arrive. */
export async function* streamChat(body: unknown, signal: AbortSignal): AsyncGenerator<ChatEvent> {
  const res = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  if (!res.ok || !res.body) {
    let detail = `${res.status} ${res.statusText}`
    try {
      const err = await res.json()
      detail = typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail)
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let end: number
    while ((end = buffer.indexOf('\n\n')) >= 0) {
      const raw = buffer.slice(0, end)
      buffer = buffer.slice(end + 2)
      const data = raw
        .split('\n')
        .filter((l) => l.startsWith('data:'))
        .map((l) => l.slice(5).trim())
        .join('')
      if (data) yield JSON.parse(data) as ChatEvent
    }
  }
}
