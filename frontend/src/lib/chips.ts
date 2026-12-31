import type { Chip } from '../types'

/** "q3.pdf p.12-13" or "thesis.md L3-9": where a quoted passage comes from. */
export function chipLabel(c: Chip): string {
  const name = c.file.split('/').pop()
  if (c.start_line) return `${name} L${c.start_line}${c.end_line && c.end_line !== c.start_line ? `-${c.end_line}` : ''}`
  if (c.page) return `${name} p.${c.page}${c.end_page && c.end_page !== c.page ? `-${c.end_page}` : ''}`
  return name ?? c.file
}
