import type { TreeNode } from './types'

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
  health: () => fetch('/api/health').then((r) => json<{ ok: boolean; data_tools: string }>(r)),
  text: (path: string) =>
    fetch(`/api/files/text?path=${encodeURIComponent(path)}`).then((r) =>
      json<{ path: string; content: string; truncated: boolean }>(r),
    ),
  rawUrl: (path: string) => `/api/files/raw?path=${encodeURIComponent(path)}`,
  upload: (dir: string, files: File[]) => {
    const form = new FormData()
    form.append('dir', dir)
    files.forEach((f) => form.append('files', f))
    return fetch('/api/files/upload', { method: 'POST', body: form }).then((r) =>
      json<{ saved: string[]; errors: { name: string; error: string }[] }>(r),
    )
  },
}
