import type { ToolStep } from '../types'

export const base = (p: unknown) => String(p ?? '').split('/').pop()

/** 1234 -> "1.2k" (the size of a file the model is still writing). */
const kb = (n?: number) => (n ? (n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n)) : '')

export interface StepLabel {
  label: string
  /** the file the step worked on; clicking the step opens it */
  path?: string
  page?: number
}

const outcome = (s: ToolStep, running: string, failed: string, done: string) =>
  s.status === 'running' ? running : s.status === 'error' ? failed : done

/** What a tool step says in the chat: "Read q3.pdf p.12", "Searched …", and the file it can open. */
export function describeStep(s: ToolStep): StepLabel {
  const i = s.input as Record<string, unknown>
  const path = typeof i.path === 'string' ? i.path : undefined
  const stockFile = (file: string) => (typeof i.stock === 'string' ? `stocks/${i.stock.toUpperCase()}/${file}` : undefined)

  if (s.status === 'running' && (s.name === 'edit_file' || s.name === 'write_file')) {
    return { label: `Writing ${path ? base(path) : 'a file'}${s.chars ? ` · ${kb(s.chars)} chars` : '…'}`, path }
  }
  // The model is still writing the call, so the file is not known yet.
  if (s.status === 'running' && !path && ['read_file', 'search_in_file'].includes(s.name)) {
    return { label: s.name === 'search_in_file' ? 'Searching a file…' : 'Reading a file…' }
  }
  if (s.status === 'running' && s.name === 'download_document') {
    return { label: `Downloading ${String(i.label ?? 'document')}…` }
  }
  switch (s.name) {
    case 'list_files':
      return { label: `Listed ${path || 'stocks'}` }
    case 'read_file': {
      if (path?.toLowerCase().endsWith('.pdf')) {
        return { label: `Read ${base(path)} p.${i.start ?? 1}${i.end ? `-${i.end}` : ''}`, path, page: Number(i.start ?? 1) }
      }
      return { label: `Read ${base(path)}${i.start ? ` L${i.start}-${i.end ?? ''}` : ''}`, path }
    }
    case 'search_in_file':
      return { label: `Searched ${base(path)} for “${i.query}”`, path }
    case 'search_documents':
      return { label: `Searched ${typeof i.stock === 'string' ? i.stock.toUpperCase() : 'the documents'} for “${i.query}”` }
    case 'refresh_financials':
      return { label: outcome(s, 'Refreshing Screener data…', 'Screener refresh failed', 'Refreshed Screener data'), path: stockFile('financials/screener.md') }
    case 'calculate_ratios':
      return {
        label: outcome(s, 'Calculating ratios…', 'Ratio calculation failed', `Calculated ${Array.isArray(i.ratios) ? i.ratios.length : ''} ratios`.replace('  ', ' ')),
      }
    case 'save_custom_ratios':
      return { label: outcome(s, 'Calculating custom ratios…', 'Custom ratios failed', 'Wrote custom ratios'), path: stockFile('financials/custom-ratios.md') }
    case 'add_peer':
      return { label: outcome(s, `Adding peer ${String(i.peer ?? '')}…`, `Could not add peer ${String(i.peer ?? '')}`, `Added peer ${String(i.peer ?? '').toUpperCase()}`) }
    case 'load_skill':
      return { label: `Loaded skill · ${String(i.name ?? '')}` }
    case 'write_file':
      return { label: s.status === 'error' ? `Write failed (${base(path)})` : `Wrote ${base(path)}`, path }
    case 'edit_file':
      return { label: s.status === 'error' ? `Edit failed (${base(path)})` : `Edited ${base(path)}`, path }
    case 'download_document': {
      const saved = /^Saved (stocks\/\S+\.pdf)/.exec(s.summary ?? '')?.[1] ?? /^Already in the workspace: (stocks\/\S+\.pdf)/.exec(s.summary ?? '')?.[1]
      return {
        label: s.status === 'error' ? `Download failed (${i.label ?? 'document'})` : `Downloaded ${saved ? base(saved) : String(i.label ?? 'document')}`,
        path: saved,
      }
    }
    default: {
      const what = s.name.replace(/^get_/, '').replace(/_/g, ' ')
      const sym = typeof i.symbol === 'string' ? ` · ${i.symbol}` : typeof i.query === 'string' ? ` · ${i.query}` : ''
      return { label: `Fetched ${what}${sym}` }
    }
  }
}
