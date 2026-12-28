/** Best-effort mapping from selected (rendered) text back to line numbers of the markdown source. */
export function locateLines(source: string, selected: string): { start: number; end: number } | null {
  const sel = selected.trim()
  if (!sel) return null

  let from = source.indexOf(sel)
  let to = from >= 0 ? from + sel.length : -1

  if (from < 0) {
    // Rendered text drops markdown syntax, so match the first and last few words with any non-word gap.
    const words = sel.split(/\s+/).filter(Boolean)
    const head = words.slice(0, 6).map(escapeRe).join('[\\s\\W]+')
    const tail = words.slice(-6).map(escapeRe).join('[\\s\\W]+')
    const h = new RegExp(head, 'i').exec(source)
    if (!h) return null
    from = h.index
    const rest = source.slice(from)
    const t = new RegExp(tail, 'i').exec(rest)
    to = t ? from + t.index + t[0].length : from + h[0].length
  }

  const lineOf = (offset: number) => source.slice(0, offset).split('\n').length
  return { start: lineOf(from), end: lineOf(Math.max(to - 1, from)) }
}

function escapeRe(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

export function fileKind(path: string): 'markdown' | 'pdf' | 'text' | 'other' {
  const ext = path.slice(path.lastIndexOf('.')).toLowerCase()
  if (ext === '.md') return 'markdown'
  if (ext === '.pdf') return 'pdf'
  if (['.txt', '.csv', '.json'].includes(ext)) return 'text'
  return 'other'
}

export function stockOf(path: string | null): string | null {
  if (!path) return null
  const parts = path.split('/')
  return parts[0] === 'stocks' && parts[1] ? parts[1] : null
}
