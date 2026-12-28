import { Check, Loader2, Search, Sparkles, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { api } from '../api'
import { Avatar } from './Avatar'

interface Props {
  onClose: () => void
  onSubmit: (symbol: string, name: string | undefined, runFirstLook: boolean) => Promise<void>
  /** 'ready' | 'starting' | 'unavailable: ...' | 'disabled' */
  dataStatus: string
}

interface Candidate {
  symbol: string
  name?: string
  added: boolean
  manual?: boolean
}

const SYMBOL_OK = /^[A-Za-z0-9][A-Za-z0-9&._-]{0,29}$/
const PREF_KEY = 'addCompany.runFirstLook'

export function AddCompanyDialog({ onClose, onSubmit, dataStatus }: Props) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<Candidate[]>([])
  const [searching, setSearching] = useState(false)
  const [available, setAvailable] = useState(true)
  const [active, setActive] = useState(0)
  const [picked, setPicked] = useState<Candidate | null>(null)
  const [runFirstLook, setRunFirstLook] = useState(() => localStorage.getItem(PREF_KEY) !== 'false')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => inputRef.current?.focus(), [])
  useEffect(() => localStorage.setItem(PREF_KEY, String(runFirstLook)), [runFirstLook])

  // Debounced lookup. A newer keystroke cancels the request still in flight.
  useEffect(() => {
    const q = query.trim()
    setError(null)
    if (picked && q === picked.symbol) return
    setPicked(null)
    if (q.length < 2) {
      setResults([])
      setSearching(false)
      return
    }
    setSearching(true)
    const ctrl = new AbortController()
    const t = setTimeout(() => {
      api
        .searchCompanies(q, ctrl.signal)
        .then((r) => {
          setAvailable(r.available)
          setResults(r.results.map((x) => ({ ...x })))
          setActive(0)
          setSearching(false)
        })
        .catch((e: Error) => {
          if (e.name !== 'AbortError') {
            setAvailable(false)
            setResults([])
            setSearching(false)
          }
        })
    }, 280)
    return () => {
      clearTimeout(t)
      ctrl.abort()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query])

  const typed = query.trim().toUpperCase()
  const manual: Candidate | null =
    SYMBOL_OK.test(typed) && !results.some((r) => r.symbol === typed) ? { symbol: typed, added: false, manual: true } : null
  const rows: Candidate[] = [...results, ...(manual && !searching ? [manual] : [])]

  const choose = (c: Candidate) => {
    if (c.added) return
    setPicked(c)
    setQuery(c.symbol)
    setResults([])
  }

  const submit = async (c: Candidate | null = picked) => {
    if (!c || submitting) return
    setSubmitting(true)
    setError(null)
    try {
      await onSubmit(c.symbol, c.name, runFirstLook)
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
      else if (rows[active]) {
        choose(rows[active])
      }
    }
  }

  const toolsDown = !available || dataStatus.startsWith('unavailable') || dataStatus === 'disabled'
  const label = picked ? (picked.name ?? picked.symbol) : null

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
            {searching ? <Loader2 size={18} className="spin" /> : <Search size={18} />}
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
            <div className="results">
              <div className="result picked">
                <Avatar symbol={picked.symbol} large />
                <span className="who">
                  <span className="co">{label}</span>
                  <span className="sym">{picked.symbol}{picked.manual ? ' · symbol entered by hand' : ''}</span>
                </span>
              </div>
            </div>
          ) : (
            <div className="results" role="listbox">
              {rows.map((c, i) => (
                <button
                  key={c.symbol + (c.manual ? ':m' : '')}
                  className={`result ${i === active ? 'active' : ''}`}
                  role="option"
                  aria-selected={i === active}
                  disabled={c.added}
                  onMouseEnter={() => setActive(i)}
                  onClick={() => choose(c)}
                >
                  <Avatar symbol={c.symbol} large />
                  <span className="who">
                    <span className="co">{c.manual ? `Use “${c.symbol}” as the symbol` : c.name}</span>
                    <span className="sym">{c.manual ? 'Not found in search? Enter the exact NSE symbol.' : c.symbol}</span>
                  </span>
                  {c.added && <span className="tag ok">Already added</span>}
                </button>
              ))}
              {!searching && query.trim().length >= 2 && rows.length === 0 && (
                <div className="search-note">No match. Check the spelling, or type the NSE symbol exactly.</div>
              )}
              {query.trim().length < 2 && (
                <div className="search-note">
                  {toolsDown
                    ? 'Company search is offline right now. You can still type the NSE symbol, for example POLYCAB.'
                    : 'Start typing to search listed companies.'}
                </div>
              )}
            </div>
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
