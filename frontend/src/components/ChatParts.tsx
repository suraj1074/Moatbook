import { AlertTriangle, Brain, Check, ChevronRight, Loader2, Wrench } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { ChatMessage, Chip, ToolStep } from '../types'
import { Markdown } from './Markdown'

export const uid = () => Math.random().toString(36).slice(2, 10)
export const base = (p: unknown) => String(p ?? '').split('/').pop()

const kb = (n?: number) => (n ? (n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n)) : '')

export function describeStep(s: ToolStep): { label: string; path?: string; page?: number } {
  const i = s.input as Record<string, unknown>
  const path = typeof i.path === 'string' ? i.path : undefined
  if (s.status === 'running' && (s.name === 'edit_file' || s.name === 'write_file')) {
    return { label: `Writing ${path ? base(path) : 'a file'}${s.chars ? ` · ${kb(s.chars)} chars` : '…'}`, path }
  }
  // The model is still writing the call, so the file is not known yet.
  if (s.status === 'running' && !path && ['read_file', 'read_pdf_pages', 'search_in_file'].includes(s.name)) {
    return { label: s.name === 'search_in_file' ? 'Searching a file…' : 'Reading a file…' }
  }
  if (s.status === 'running' && s.name === 'download_document') {
    return { label: `Downloading ${String(i.label ?? 'document')}…` }
  }
  switch (s.name) {
    case 'list_files':
      return { label: `Listed ${path || 'stocks'}` }
    case 'read_file':
      return { label: `Read ${base(path)}${i.start_line ? ` L${i.start_line}-${i.end_line ?? ''}` : ''}`, path }
    case 'read_pdf_pages':
      return {
        label: `Read ${base(path)} p.${i.start_page ?? 1}${i.end_page ? `-${i.end_page}` : ''}`,
        path,
        page: Number(i.start_page ?? 1),
      }
    case 'search_in_file':
      return { label: `Searched ${base(path)} for “${i.query}”`, path }
    case 'refresh_financials':
      return { label: s.status === 'running' ? 'Refreshing Screener data…' : s.status === 'error' ? 'Screener refresh failed' : 'Refreshed Screener data', path: typeof i.stock === 'string' ? `stocks/${i.stock.toUpperCase()}/financials/screener.md` : undefined }
    case 'archive_thesis':
      return { label: s.status === 'running' ? 'Archiving the thesis…' : s.status === 'error' ? 'Archive failed' : 'Archived the previous thesis' }
    case 'load_instructions':
      return { label: `Loaded instructions · ${String(i.name ?? '')}` }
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

export function chipLabel(c: Chip): string {
  const name = c.file.split('/').pop()
  if (c.start_line) return `${name} L${c.start_line}${c.end_line && c.end_line !== c.start_line ? `-${c.end_line}` : ''}`
  if (c.page) return `${name} p.${c.page}${c.end_page && c.end_page !== c.page ? `-${c.end_page}` : ''}`
  return name ?? c.file
}

function StepChip({ step, onCite }: { step: ToolStep; onCite: (path: string, page?: number) => void }) {
  const d = describeStep(step)
  return (
    <button
      className={`step ${step.status}`}
      title={step.summary}
      disabled={!d.path}
      onClick={() => d.path && onCite(d.path, d.page)}
    >
      {step.status === 'running' ? <Loader2 size={12} className="spin" /> : step.status === 'ok' ? <Check size={12} /> : <AlertTriangle size={12} />}
      <Wrench size={11} />
      {d.label}
    </button>
  )
}

/** Long runs (a first look makes 40+ calls) show the latest few steps and fold the rest away. */
export function Steps({ steps, onCite }: { steps: ToolStep[]; onCite: (path: string, page?: number) => void }) {
  const [all, setAll] = useState(false)
  const SHOWN = 5
  const foldable = steps.length > SHOWN + 2
  const visible = foldable && !all ? steps.slice(-SHOWN) : steps
  const failed = steps.filter((s) => s.status === 'error').length
  return (
    <div className="steps">
      {foldable && (
        <button className="steps-toggle" onClick={() => setAll((a) => !a)}>
          {all ? 'Hide earlier steps' : `${steps.length - SHOWN} earlier steps${failed ? ` (${failed} failed)` : ''}`}
        </button>
      )}
      {visible.map((s) => <StepChip key={s.id} step={s} onCite={onCite} />)}
    </div>
  )
}

const clock = (ms: number) => {
  const s = Math.max(Math.floor(ms / 1000), 0)
  return s >= 60 ? `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, '0')}s` : `${s}s`
}

/** Always-moving status line for a running reply, so a long step never looks like a hang. */
export function WorkingBar({ message }: { message: ChatMessage }) {
  const [now, setNow] = useState(Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(id)
  }, [])
  const running = [...(message.steps ?? [])].reverse().find((s) => s.status === 'running')
  const quiet = now - (message.lastEventAt ?? now)
  let activity = 'Working'
  if (running) activity = describeStep(running).label
  else if (!message.text) activity = message.thinking || quiet > 8000 ? 'Thinking' : 'Working'
  else activity = 'Writing the answer'
  return (
    <div className="working">
      <Loader2 size={13} className="spin" />
      <span className="working-activity">{activity}</span>
      <span className="working-time">{clock(now - (message.startedAt ?? now))}</span>
      {quiet > 8000 && <span className="working-quiet">no update for {clock(quiet)}, still running</span>}
    </div>
  )
}

/** The model's reasoning. Open and following along while it thinks, folded away once the answer starts. */
export function Thinking({ text, live }: { text: string; live: boolean }) {
  const [userOpen, setUserOpen] = useState<boolean | null>(null)
  const body = useRef<HTMLDivElement>(null)
  const open = userOpen ?? live
  useEffect(() => {
    if (live && open && body.current) body.current.scrollTop = body.current.scrollHeight
  }, [text, live, open])
  return (
    <div className={`thinking${live ? ' live' : ''}`}>
      <button className="thinking-head" onClick={() => setUserOpen(!open)} aria-expanded={open}>
        <ChevronRight size={13} className={open ? 'open' : ''} />
        <Brain size={13} />
        {live ? 'Thinking…' : 'Thought process'}
      </button>
      {open && (
        <div className="thinking-body" ref={body}>
          <Markdown text={text} />
        </div>
      )}
    </div>
  )
}
