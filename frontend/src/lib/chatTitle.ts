/** A short title for a new chat, from its first message. */
export function titleFor(text: string): string {
  const t = text.trim()
  if (/^\/first-look\b/i.test(t)) return 'First look'
  if (/^\/reassess\b/i.test(t)) return 'Reassess'
  const line = t.split('\n').find((l) => l.trim()) ?? ''
  const clean = line.replace(/\s+/g, ' ').trim()
  if (!clean) return 'New chat'
  return clean.length > 60 ? `${clean.slice(0, 57).trimEnd()}…` : clean
}

/** "Dec 27", or the time when it is today. */
export function shortDate(iso: string, now: Date = new Date()): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  if (d.toDateString() === now.toDateString()) return d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
  return d.toLocaleDateString([], { month: 'short', day: 'numeric' })
}
