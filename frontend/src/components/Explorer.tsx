import {
  ChevronDown,
  ChevronRight,
  File as FileIcon,
  FileSpreadsheet,
  FileText,
  Folder,
  FolderOpen,
  PanelLeftClose,
  Plus,
  RefreshCw,
  TrendingUp,
  Upload,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { DragEvent } from 'react'
import type { TreeNode } from '../types'
import { Avatar } from './Avatar'

interface Props {
  stocks: TreeNode[]
  openPath: string | null
  activeStock: string | null
  onOpenFile: (path: string) => void
  onSelectStock: (symbol: string) => void
  onRefresh: () => void
  onAddCompany: () => void
  onUpload: (dir: string, files: File[]) => Promise<void>
  dataStatus: string
  onCollapse: () => void
}

const EXPANDED_KEY = 'explorer.expanded.v1'

/** Files dropped on a company or on sources/ itself are not filed by type; they go to sources/other. */
const uploadTarget = (node: TreeNode) =>
  node.is_stock ? `${node.path}/sources/other` : /^stocks\/[^/]+\/sources$/.test(node.path) ? `${node.path}/other` : node.path

function loadExpanded(): Set<string> {
  try {
    return new Set(JSON.parse(localStorage.getItem(EXPANDED_KEY) ?? '[]'))
  } catch {
    return new Set()
  }
}

function hasFiles(e: DragEvent): boolean {
  return Array.from(e.dataTransfer.types).includes('Files')
}

function iconFor(name: string) {
  const ext = name.slice(name.lastIndexOf('.')).toLowerCase()
  if (['.csv', '.xlsx', '.xls'].includes(ext)) return <FileSpreadsheet size={15} />
  if (['.pdf', '.md', '.txt', '.docx', '.pptx'].includes(ext)) return <FileText size={15} />
  return <FileIcon size={15} />
}

const statusLabel = (s: string) =>
  s === 'ready' ? 'Screener data ready' : s === 'starting' ? 'Screener data starting…' : s === 'disabled' ? 'Screener data off' : 'Screener data unavailable'

export function Explorer({
  stocks, openPath, activeStock, onOpenFile, onSelectStock, onRefresh, onAddCompany, onUpload, dataStatus, onCollapse,
}: Props) {
  const [expanded, setExpanded] = useState<Set<string>>(loadExpanded)
  const [dropTarget, setDropTarget] = useState<string | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const uploadDir = useRef<string>('')

  useEffect(() => {
    localStorage.setItem(EXPANDED_KEY, JSON.stringify([...expanded]))
  }, [expanded])

  const toggle = (path: string, force?: boolean) =>
    setExpanded((prev) => {
      const next = new Set(prev)
      const open = force ?? !next.has(path)
      if (open) next.add(path)
      else next.delete(path)
      return next
    })

  const startUpload = (dir: string) => {
    uploadDir.current = dir
    fileInput.current?.click()
  }

  const renderNode = (node: TreeNode, depth: number) => {
    const pad = { paddingLeft: 8 + depth * 14 }
    if (node.type === 'file') {
      return (
        <div
          key={node.path}
          className={`row file ${openPath === node.path ? 'selected' : ''}`}
          style={pad}
          onClick={() => onOpenFile(node.path)}
          title={node.path}
        >
          <span className="chev" />
          {iconFor(node.name)}
          <span className="name">{node.name}</span>
        </div>
      )
    }
    const isOpen = expanded.has(node.path)
    return (
      <div key={node.path}>
        <div
          className={`row dir ${node.is_stock ? 'stock' : ''} ${node.is_stock && activeStock === node.name ? 'active' : ''} ${dropTarget === node.path ? 'drop' : ''}`}
          style={node.is_stock ? undefined : pad}
          onClick={() => {
            toggle(node.path)
            const sym = node.path.split('/')[1]
            if (sym) onSelectStock(sym)
          }}
          onDragOver={(e) => {
            if (!hasFiles(e)) return
            e.preventDefault()
            e.stopPropagation()
            setDropTarget(node.path)
          }}
          onDragLeave={() => setDropTarget((t) => (t === node.path ? null : t))}
          onDrop={(e) => {
            if (!hasFiles(e)) return
            e.preventDefault()
            e.stopPropagation()
            setDropTarget(null)
            toggle(node.path, true)
            void onUpload(uploadTarget(node), Array.from(e.dataTransfer.files))
          }}
          title={node.path}
        >
          {node.is_stock ? (
            <Avatar symbol={node.name} />
          ) : (
            <>
              <span className="chev">{isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</span>
              {isOpen ? <FolderOpen size={15} /> : <Folder size={15} />}
            </>
          )}
          <span className="name">{node.name}</span>
          {node.is_stock && <span className="chev">{isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</span>}
          <button
            className="icon-btn hover-only"
            style={{ width: 24, height: 24 }}
            title={`Upload files to ${uploadTarget(node)}`}
            onClick={(e) => {
              e.stopPropagation()
              startUpload(uploadTarget(node))
            }}
          >
            <Upload size={13} />
          </button>
        </div>
        {isOpen && node.children?.map((c) => renderNode(c, node.is_stock ? 0 : depth + 1))}
      </div>
    )
  }

  return (
    <div className="explorer">
      <div className="brand">
        <span className="brand-mark"><TrendingUp size={17} /></span>
        <span>
          <div className="brand-name">Stock Workspace</div>
          <div className="brand-sub">Fundamental research</div>
        </span>
        <span className="spacer" />
        <button className="icon-btn" title="Refresh (picks up files you copied in on disk)" onClick={onRefresh}>
          <RefreshCw size={15} />
        </button>
        <button className="icon-btn" title="Hide the sidebar (Ctrl/Cmd+B)" onClick={onCollapse}>
          <PanelLeftClose size={15} />
        </button>
      </div>

      <div className="side-actions">
        <button className="btn primary block" onClick={onAddCompany} title="Add a company (Ctrl/Cmd+K)">
          <Plus size={16} /> Add company
        </button>
      </div>

      {stocks.length > 0 && <div className="side-label">Companies</div>}
      <div className="tree">
        {stocks.length === 0 && (
          <div className="side-empty">
            <p>No companies yet.<br />Add one to get started.</p>
          </div>
        )}
        {stocks.map((s) => renderNode(s, 0))}
      </div>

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
