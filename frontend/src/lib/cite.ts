/**
 * Sources are written as [stocks/TCS/filings/AR-2025.pdf p.45], [...pdf p.5,9], [...pdf p.42-43, 163-164]
 * or [stocks/TCS/thesis.md L10-14], in chat answers and in the markdown files the AI writes.
 * `linkCitations` rewrites each one into clickable pills (markdown links with a cite: URL). A list of pages
 * becomes one pill per page, so each can be opened.
 */
const NUM = String.raw`\d+(?:\s*[-–]\s*\d+)?`
const CITE_RE = new RegExp(
  String.raw`\[(stocks\/[^\][]+?\.(?:pdf|md|txt|csv|json))(?:\s*[,:]?\s*(p\.?|pp\.?|pages?|L|lines?)\s*(${NUM}(?:\s*,\s*${NUM})*))?\]`,
  'gi',
)

const clean = (s: string) => s.replace(/[[\]]/g, '')

function pill(label: string, path: string, page?: number): string {
  const params = new URLSearchParams({ path })
  if (page) params.set('page', String(page))
  return `[${clean(label)}](cite:open?${params.toString()})`
}

export function linkCitations(text: string): string {
  return text.replace(CITE_RE, (_m, path: string, kind: string | undefined, spec: string | undefined) => {
    const name = path.split('/').pop() ?? path
    if (!kind || !spec) return pill(name, path)

    const compact = spec.replace(/\s*([-–,])\s*/g, '$1')
    if (!/^p/i.test(kind)) return pill(`${name} L${compact}`, path) // line references open the file

    return compact
      .split(',')
      .map((part, i) => pill(i === 0 ? `${name} p.${part}` : part, path, parseInt(part, 10)))
      .join(' ')
  })
}

export function parseCite(href: string): { path: string; page?: number } | null {
  if (!href.startsWith('cite:')) return null
  const params = new URLSearchParams(href.slice(href.indexOf('?') + 1))
  const path = params.get('path')
  if (!path) return null
  const page = params.get('page')
  return { path, page: page ? Number(page) : undefined }
}
