import { Plus, Sparkles } from 'lucide-react'
import { Avatar } from './Avatar'

const SUGGESTIONS = [
  'Summarise the key risks in the latest annual report',
  'What did management say about margins on the last call?',
  'How has cash conversion trended over five years?',
]

interface Props {
  stock: string | null
  /** the company has no first-look report yet, so offer to run one */
  offerFirstLook: boolean
  onFirstLook: () => void
  /** put a suggested question in the message box */
  onSuggest: (question: string) => void
  /** without it, the welcome screen has no Add company button */
  onAddCompany?: () => void
}

/** What a chat shows before the first message: the company, a first-look offer, and some questions to start with. */
export function EmptyChat({ stock, offerFirstLook, onFirstLook, onSuggest, onAddCompany }: Props) {
  if (!stock) {
    return (
      <div className="hero">
        <h2>Welcome</h2>
        <p>Add a company to start. You can also ask a general question here.</p>
        {onAddCompany && (
          <button className="btn primary" onClick={onAddCompany}>
            <Plus size={16} /> Add a company
          </button>
        )}
      </div>
    )
  }
  return (
    <div className="hero">
      <Avatar symbol={stock} large />
      <h2>{stock}</h2>
      <p>Ask anything about this company. Answers are grounded in your documents and cite the page.</p>
      {offerFirstLook && (
        <div className="hero-card">
          <span className="icon"><Sparkles size={18} /></span>
          <span className="body">
            <div className="t">Run a first-look analysis</div>
            <div className="d">Pull the data and key documents, form hypotheses, and set up a deep-dive agenda.</div>
          </span>
          <button className="btn primary" onClick={onFirstLook}>Start</button>
        </div>
      )}
      <div className="suggestions">
        {SUGGESTIONS.map((q) => (
          <button key={q} className="suggestion" onClick={() => onSuggest(q)}>
            {q}
          </button>
        ))}
      </div>
    </div>
  )
}
