import { AlertTriangle, Brain, Check, ChevronRight, Loader2, Wrench } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { describeStep } from '../lib/steps'
import type { ChatMessage, ToolStep } from '../types'
import { Markdown } from './Markdown'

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
