import { PanelLeftClose, Plus, RefreshCw, TrendingUp } from 'lucide-react'
import { useRef } from 'react'
import type { TreeNode } from '../types'
import { FileTree } from './FileTree'

interface Props {
  stocks: TreeNode[]
  openPath: string | null
  activeStock: string | null
  onOpenFile: (path: string) => void
  onSelectStock: (symbol: string) => void
  onRefresh: () => void
  /** without it, the Add company button is not shown */
  onAddCompany?: () => void
  onUpload: (dir: string, files: File[]) => Promise<void>
  onPromote: (symbol: string) => void
  dataStatus: string
  onCollapse: () => void
}

const statusLabel = (s: string) =>
  s === 'ready' ? 'Screener data ready' : s === 'starting' ? 'Screener data starting…' : s === 'disabled' ? 'Screener data off' : 'Screener data unavailable'

/** The left side: the companies with their files, the Add company button, and the state of the data tools. */
export function Explorer({ stocks, onRefresh, onAddCompany, onUpload, dataStatus, onCollapse, ...tree }: Props) {
  const fileInput = useRef<HTMLInputElement>(null)
  const uploadDir = useRef<string>('')

  const pickUpload = (dir: string) => {
    uploadDir.current = dir
    fileInput.current?.click()
  }

  return (
    <div className="explorer">
      <div className="brand">
        <span className="brand-mark"><TrendingUp size={17} /></span>
        <span>
          <div className="brand-name">Moatbook</div>
          <div className="brand-sub">Indian stock research</div>
        </span>
        <span className="spacer" />
        <button className="icon-btn" title="Refresh (picks up files you copied in on disk)" onClick={onRefresh}>
          <RefreshCw size={15} />
        </button>
        <button className="icon-btn" title="Hide the sidebar (Ctrl/Cmd+B)" onClick={onCollapse}>
          <PanelLeftClose size={15} />
        </button>
      </div>
      {onAddCompany && (
        <div className="side-actions">
          <button className="btn primary block" onClick={onAddCompany} title="Add a company (Ctrl/Cmd+K)">
            <Plus size={16} /> Add company
          </button>
        </div>
      )}
      {stocks.length > 0 && <div className="side-label">Companies</div>}
      <FileTree stocks={stocks} onUpload={onUpload} onPickUpload={pickUpload} {...tree} />
      <div className="side-foot">
        <div className={`data-status ${dataStatus.split(':')[0]}`} title={dataStatus}>
          <span className="dot" />
          {statusLabel(dataStatus)}
        </div>
        {stocks.length > 0 && (
          <div className="hint">
            Drop a document onto the <code>sources/</code> subfolder it belongs in (<code>concalls/</code>, <code>annual-reports/</code>…). Dropped on the company, it goes to <code>sources/other/</code>.
          </div>
        )}
      </div>
      <input
        ref={fileInput}
        type="file"
        multiple
        hidden
        onChange={(e) => {
          const files = Array.from(e.target.files ?? [])
          e.target.value = ''
          if (files.length) void onUpload(uploadDir.current, files)
        }}
      />
    </div>
  )
}
