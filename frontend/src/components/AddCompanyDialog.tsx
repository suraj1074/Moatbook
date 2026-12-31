import { Check, Loader2, Search, Sparkles, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { useCompanySearch } from '../hooks/useCompanySearch'
import { candidateRows } from '../lib/company'
import type { Candidate } from '../lib/company'
import { CompanyResults, PickedCompany } from './CompanyResults'

interface Props {
  onClose: () => void
  onSubmit: (symbol: string, name: string | undefined, runFirstLook: boolean) => Promise<void>
  /** 'ready' | 'starting' | 'unavailable: ...' | 'disabled' */
  dataStatus: string
}

const PREF_KEY = 'addCompany.runFirstLook'

export function AddCompanyDialog({ onClose, onSubmit, dataStatus }: Props) {
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const [picked, setPicked] = useState<Candidate | null>(null)
  const [runFirstLook, setRunFirstLook] = useState(() => localStorage.getItem(PREF_KEY) !== 'false')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  const pickedText = picked !== null && query.trim() === picked.symbol // the box shows the chosen symbol: nothing to search
  const search = useCompanySearch(query, !pickedText)
  const rows = candidateRows(query, search.results, search.searching)

  useEffect(() => inputRef.current?.focus(), [])
  useEffect(() => localStorage.setItem(PREF_KEY, String(runFirstLook)), [runFirstLook])
  // Typing something else un-picks the company, and a new list starts at its first row.
  useEffect(() => {
    setError(null)
    if (!pickedText) setPicked(null)
  }, [query, pickedText])
  useEffect(() => setActive(0), [search.results])

  const choose = (c: Candidate) => {
    if (c.added) return
    setPicked(c)
    setQuery(c.symbol)
  }

  const submit = async () => {
    if (!picked || submitting) return
    setSubmitting(true)
    setError(null)
    try {
      await onSubmit(picked.symbol, picked.name, runFirstLook)
      onClose()
    } catch (e) {
      setError((e as Error).message)
      setSubmitting(false)
    }
  }

  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'Escape') onClose()
    else if (e.key === 'ArrowDown' && rows.length) {
      e.preventDefault()
      setActive((a) => Math.min(a + 1, rows.length - 1))
    } else if (e.key === 'ArrowUp' && rows.length) {
      e.preventDefault()
      setActive((a) => Math.max(a - 1, 0))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      if (picked) void submit()
      else if (rows[active]) choose(rows[active])
    }
  }

  const toolsDown = !search.available || dataStatus.startsWith('unavailable') || dataStatus === 'disabled'
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label="Add a company" onKeyDown={onKey}>
        <div className="modal-head">
          <div style={{ flex: 1 }}>
            <h2>Add a company</h2>
            <p>Search by company name or NSE symbol.</p>
          </div>
          <button className="icon-btn" onClick={onClose} title="Close (Esc)"><X size={17} /></button>
        </div>
        <div className="modal-body">
          <div className="search-field">
            {search.searching ? <Loader2 size={18} className="spin" /> : <Search size={18} />}
            <input
              ref={inputRef}
              value={query}
              placeholder="e.g. Polycab, KEI, HDFC Bank"
              onChange={(e) => setQuery(e.target.value)}
              spellCheck={false}
              autoComplete="off"
            />
            {picked && <Check size={18} style={{ color: 'var(--ok)' }} />}
          </div>
          {picked ? (
            <PickedCompany company={picked} />
          ) : (
            <CompanyResults rows={rows} active={active} onActive={setActive} onChoose={choose} searching={search.searching} query={query} toolsDown={toolsDown} />
          )}
          <label className={`option-card ${runFirstLook ? 'on' : ''}`}>
            <input type="checkbox" checked={runFirstLook} onChange={(e) => setRunFirstLook(e.target.checked)} />
            <span className="switch" />
            <span style={{ flex: 1 }}>
              <div className="t" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <Sparkles size={14} /> Run first-look analysis
              </div>
              <div className="d">
                Pulls financials, peers, the latest annual report and call transcripts, then drafts the key hypotheses,
                a view on whether a deep dive is worthwhile, and a deep-dive agenda. Takes about 3 minutes.
              </div>
            </span>
          </label>
          {error && <div className="form-error">{error}</div>}
        </div>
        <div className="modal-foot">
          <span className="hint-keys"><span><kbd>↑</kbd> <kbd>↓</kbd> move</span><span><kbd>Enter</kbd> select</span><span><kbd>Esc</kbd> close</span></span>
          <span className="spacer" />
          <button className="btn" onClick={onClose}>Cancel</button>
          <button className="btn primary" disabled={!picked || submitting} onClick={() => void submit()}>
            {submitting ? <Loader2 size={15} className="spin" /> : null}
            {runFirstLook ? 'Add and analyse' : 'Add company'}
          </button>
        </div>
      </div>
    </div>
  )
}
