import { Download, Maximize2, Minimize2, RefreshCw, X } from 'lucide-react'
import { api } from '../api'

interface Props {
  path: string
  /** only markdown and text files can be reloaded from disk */
  canReload: boolean
  onReload: () => void
  onClose: () => void
  /** widen the document by hiding the chat; without it there is no button */
  wide?: boolean
  onToggleWide?: () => void
}

/** The title of the open document and its buttons. */
export function DocHeader({ path, canReload, onReload, onClose, wide, onToggleWide }: Props) {
  const name = path.split('/').pop()
  return (
    <div className="panel-head">
      <span className="doc-meta">
        <span className="doc-title" title={path}>{name}</span>
        <span className="doc-path">{path.split('/').slice(1, -1).join(' / ')}</span>
      </span>
      <span className="spacer" />
      {onToggleWide && (
        <button className="icon-btn" title={wide ? 'Show the chat again' : 'Widen: hide the chat to see wide tables'} onClick={onToggleWide}>
          {wide ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
        </button>
      )}
      {canReload && (
        <button className="icon-btn" title="Reload from disk" onClick={onReload}>
          <RefreshCw size={14} />
        </button>
      )}
      <a className="icon-btn" title="Open raw file" href={api.rawUrl(path)} target="_blank" rel="noreferrer">
        <Download size={14} />
      </a>
      <button className="icon-btn" title="Close tab" onClick={onClose}>
        <X size={15} />
      </button>
    </div>
  )
}
