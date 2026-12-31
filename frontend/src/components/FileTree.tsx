import { ArrowUpRight, ChevronDown, ChevronRight, File as FileIcon, FileSpreadsheet, FileText, Folder, FolderOpen, Upload, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { TreeNode } from '../types'
import { hasFiles, uploadTarget } from '../lib/upload'
import { Avatar } from './Avatar'

const EXPANDED_KEY = 'explorer.expanded.v1'

function loadExpanded(): Set<string> {
  try {
    return new Set(JSON.parse(localStorage.getItem(EXPANDED_KEY) ?? '[]'))
  } catch {
    return new Set()
  }
}

/** Which folders are open, remembered between visits. */
function useExpanded() {
  const [expanded, setExpanded] = useState<Set<string>>(loadExpanded)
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
  return { expanded, toggle }
}

function iconFor(name: string) {
  const ext = name.slice(name.lastIndexOf('.')).toLowerCase()
  if (['.csv', '.xlsx', '.xls'].includes(ext)) return <FileSpreadsheet size={15} />
  if (['.pdf', '.md', '.txt', '.docx', '.pptx'].includes(ext)) return <FileText size={15} />
  return <FileIcon size={15} />
}

interface Props {
  stocks: TreeNode[]
  openPath: string | null
  activeStock: string | null
  onOpenFile: (path: string) => void
  onSelectStock: (symbol: string) => void
  onUpload: (dir: string, files: File[]) => Promise<void>
  /** the upload button of a folder: ask the user to pick files for it */
  onPickUpload: (dir: string) => void
  /** make a reference peer a company of its own */
  onPromote: (symbol: string) => void
}

export function FileTree({ stocks, openPath, activeStock, onOpenFile, onSelectStock, onUpload, onPickUpload, onPromote }: Props) {
  const { expanded, toggle } = useExpanded()
  const [dropTarget, setDropTarget] = useState<string | null>(null)

  const fileRow = (node: TreeNode, depth: number) => (
    <div
      key={node.path}
      className={`row file ${openPath === node.path ? 'selected' : ''}`}
      style={{ paddingLeft: 8 + depth * 14 }}
      onClick={() => onOpenFile(node.path)}
      title={node.path}
    >
      <span className="chev" />
      {iconFor(node.name)}
      <span className="name">{node.name}</span>
    </div>
  )

  const dropHandlers = (node: TreeNode) => ({
    onDragOver: (e: React.DragEvent) => {
      if (!hasFiles(e)) return
      e.preventDefault()
      e.stopPropagation()
      setDropTarget(node.path)
    },
    onDragLeave: () => setDropTarget((t) => (t === node.path ? null : t)),
    onDrop: (e: React.DragEvent) => {
      if (!hasFiles(e)) return
      e.preventDefault()
      e.stopPropagation()
      setDropTarget(null)
      toggle(node.path, true)
      void onUpload(uploadTarget(node), Array.from(e.dataTransfer.files))
    },
  })

  const dirRow = (node: TreeNode, depth: number) => {
    const isOpen = expanded.has(node.path)
    const chevron = <span className="chev">{isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</span>
    const classes = ['row', 'dir', node.is_stock && 'stock', node.is_peer && 'peer', node.is_stock && activeStock === node.name && 'active', dropTarget === node.path && 'drop']
    return (
      <div key={node.path}>
        <div
          className={classes.filter(Boolean).join(' ')}
          style={node.is_stock ? undefined : { paddingLeft: 8 + depth * 14 }}
          onClick={() => {
            toggle(node.path)
            const symbol = node.path.split('/')[1]
            if (symbol) onSelectStock(symbol)
          }}
          title={node.path}
          {...dropHandlers(node)}
        >
          {node.is_stock ? <Avatar symbol={node.name} /> : <>{chevron}{isOpen ? <FolderOpen size={15} /> : <Folder size={15} />}</>}
          <span className="name">{node.name}</span>
          {node.is_stock && chevron}
          {node.is_peer && (
            <button
              className="icon-btn hover-only"
              style={{ width: 24, height: 24 }}
              title={`Make ${node.name} a company of its own (adds a thesis and tracking file)`}
              onClick={(e) => {
                e.stopPropagation()
                onPromote(node.name)
              }}
            >
              <ArrowUpRight size={13} />
            </button>
          )}
          <button
            className="icon-btn hover-only"
            style={{ width: 24, height: 24 }}
            title={`Upload files to ${uploadTarget(node)}`}
            onClick={(e) => {
              e.stopPropagation()
              onPickUpload(uploadTarget(node))
            }}
          >
            <Upload size={13} />
          </button>
        </div>
        {isOpen && node.children?.map((c) => nodeRow(c, node.is_stock ? 0 : depth + 1))}
        {isOpen && node.peers && node.peers.length > 0 && peerGroup(node)}
      </div>
    )
  }

  /** The peers of a company, in a group of their own so they do not crowd the list of companies. */
  const peerGroup = (company: TreeNode) => {
    const key = `${company.path}#peers`
    const isOpen = expanded.has(key)
    return (
      <div key={key}>
        <div className="row dir" onClick={() => toggle(key)} title={`Peers of ${company.name}, kept to compare against`}>
          <span className="chev">{isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</span>
          <Users size={15} />
          <span className="name">Peers</span>
          <span className="count">{company.peers?.length}</span>
        </div>
        {isOpen && company.peers?.map((p) => dirRow(p, 1))}
      </div>
    )
  }
  const nodeRow = (node: TreeNode, depth: number) => (node.type === 'file' ? fileRow(node, depth) : dirRow(node, depth))

  return (
    <div className="tree">
      {stocks.length === 0 && (
        <div className="side-empty">
          <p>No companies yet.<br />Add one to get started.</p>
        </div>
      )}
      {stocks.map((s) => nodeRow(s, 0))}
    </div>
  )
}
