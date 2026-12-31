import { X } from 'lucide-react'
import { tabLabels } from '../lib/tabs'
import type { OpenDoc } from '../types'

interface Props {
  tabs: OpenDoc[]
  /** path of the tab being shown */
  active: string
  onActivate: (path: string) => void
  onClose: (path: string) => void
  /** the company these tabs belong to: a file of another company (a peer) is labelled with its symbol */
  home?: string | null
}

/** The open documents of a company, one tab each. A middle click closes a tab. */
export function TabStrip({ tabs, active, onActivate, onClose, home }: Props) {
  const labels = tabLabels(tabs, home)
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => {
        const on = t.path === active
        return (
          <div
            key={t.path}
            role="tab"
            aria-selected={on}
            tabIndex={0}
            className={`tab ${on ? 'on' : ''}`}
            title={t.path}
            onClick={() => onActivate(t.path)}
            onMouseDown={(e) => e.button === 1 && e.preventDefault()}
            onAuxClick={(e) => {
              if (e.button === 1) {
                e.preventDefault()
                onClose(t.path)
              }
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                onActivate(t.path)
              }
            }}
          >
            <span className="tab-name">{labels[t.path]}</span>
            <button
              className="tab-x"
              aria-label={`Close ${labels[t.path]}`}
              onClick={(e) => {
                e.stopPropagation()
                onClose(t.path)
              }}
            >
              <X size={12} />
            </button>
          </div>
        )
      })}
    </div>
  )
}
