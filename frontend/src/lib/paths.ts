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
