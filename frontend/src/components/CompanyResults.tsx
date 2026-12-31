import type { Candidate } from '../lib/company'
import { MIN_QUERY } from '../lib/company'
import { Avatar } from './Avatar'

interface Props {
  rows: Candidate[]
  /** the row the arrow keys are on */
  active: number
  onActive: (index: number) => void
  onChoose: (c: Candidate) => void
  searching: boolean
  query: string
  /** the data service is down, so search cannot help */
  toolsDown: boolean
}

/** The companies found for what was typed, and a hint when there is nothing to list. */
export function CompanyResults({ rows, active, onActive, onChoose, searching, query, toolsDown }: Props) {
  const typedEnough = query.trim().length >= MIN_QUERY
  return (
    <div className="results" role="listbox">
      {rows.map((c, i) => (
        <button
          key={c.symbol + (c.manual ? ':m' : '')}
          className={`result ${i === active ? 'active' : ''}`}
          role="option"
          aria-selected={i === active}
          disabled={c.added}
          onMouseEnter={() => onActive(i)}
          onClick={() => onChoose(c)}
        >
          <Avatar symbol={c.symbol} large />
          <span className="who">
            <span className="co">{c.manual ? `Use “${c.symbol}” as the symbol` : c.name}</span>
            <span className="sym">{c.manual ? 'Not found in search? Enter the exact NSE symbol.' : c.symbol}</span>
          </span>
          {c.added && <span className="tag ok">Already added</span>}
        </button>
      ))}
      {!searching && typedEnough && rows.length === 0 && (
        <div className="search-note">No match. Check the spelling, or type the NSE symbol exactly.</div>
      )}
      {!typedEnough && (
        <div className="search-note">
          {toolsDown
            ? 'Company search is offline right now. You can still type the NSE symbol, for example POLYCAB.'
            : 'Start typing to search listed companies.'}
        </div>
      )}
    </div>
  )
}

/** The company that was picked, shown in place of the list. */
export function PickedCompany({ company }: { company: Candidate }) {
  return (
    <div className="results">
      <div className="result picked">
        <Avatar symbol={company.symbol} large />
        <span className="who">
          <span className="co">{company.name ?? company.symbol}</span>
          <span className="sym">{company.symbol}{company.manual ? ' · symbol entered by hand' : ''}</span>
        </span>
      </div>
    </div>
  )
}
