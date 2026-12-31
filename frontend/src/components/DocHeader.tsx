import { Download, RefreshCw, X } from 'lucide-react'
import { api } from '../api'

interface Props {
  path: string
  /** only markdown and text files can be reloaded from disk */
  canReload: boolean
  onReload: () => void
  onClose: () => void
}

/** The title of the open document and its buttons. */
export function DocHeader({ path, canReload, onReload, onClose }: Props) {
  const name = path.split('/').pop()
  return (
    <div className="panel-head">
      <span className="doc-meta">
        <span className="doc-title" title={path}>{name}</span>
        <span className="doc-path">{path.split('/').slice(1, -1).join(' / ')}</span>
      </span>
      <span className="spacer" />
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
