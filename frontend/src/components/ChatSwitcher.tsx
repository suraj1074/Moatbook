import { Check, ChevronDown, MessageSquare, Pencil, Plus, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { shortDate } from '../lib/chatTitle'
import type { ChatMeta } from '../types'

interface Props {
  chats: ChatMeta[]
  activeId: string
  /** the current chat has not been started yet (no messages sent) */
  isDraft: boolean
  title: string
  onSelect: (id: string) => void
  onNew: () => void
  onRename: (id: string, title: string) => void
  onDelete: (id: string) => void
}

/** The chat title in the panel header, with a menu of this company's earlier chats. */
export function ChatSwitcher({ chats, activeId, isDraft, title, onSelect, onNew, onRename, onDelete }: Props) {
  const [open, setOpen] = useState(false)
  const [renaming, setRenaming] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const box = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const commitRename = () => {
    if (renaming && draft.trim()) onRename(renaming, draft.trim())
    setRenaming(null)
  }

  return (
    <div className="switcher" ref={box}>
      <button className="switcher-btn" onClick={() => setOpen((o) => !o)} title="Switch chat">
        <MessageSquare size={14} />
        <span className="switcher-title">{title}</span>
        <ChevronDown size={14} />
      </button>

      {open && (
        <div className="switcher-menu" role="menu">
          <button
            className="switcher-new"
            onClick={() => {
              onNew()
              setOpen(false)
            }}
          >
            <Plus size={15} /> New chat
          </button>
          <div className="switcher-list">
            {isDraft && (
              <div className="switcher-item active">
                <span className="si-main"><span className="si-title">New chat</span><span className="si-meta">not started</span></span>
                <Check size={14} />
              </div>
            )}
            {chats.length === 0 && !isDraft && <div className="si-empty">No earlier chats.</div>}
            {chats.map((c) => (
              <div key={c.id} className={`switcher-item ${c.id === activeId ? 'active' : ''}`}>
                {renaming === c.id ? (
                  <input
                    autoFocus
                    className="si-input"
                    value={draft}
                    maxLength={80}
                    onChange={(e) => setDraft(e.target.value)}
                    onBlur={commitRename}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') commitRename()
                      if (e.key === 'Escape') setRenaming(null)
                    }}
                  />
                ) : (
                  <button
                    className="si-main"
                    onClick={() => {
                      onSelect(c.id)
                      setOpen(false)
                    }}
                  >
                    <span className="si-title">{c.title}</span>
                    <span className="si-meta">{shortDate(c.updated)} · {c.count} message{c.count === 1 ? '' : 's'}</span>
                  </button>
                )}
                {renaming !== c.id && (
                  <span className="si-actions">
                    <button
                      className="icon-btn"
                      style={{ width: 24, height: 24 }}
                      title="Rename"
                      onClick={() => {
                        setDraft(c.title)
                        setRenaming(c.id)
                      }}
                    >
                      <Pencil size={13} />
                    </button>
                    <button
                      className="icon-btn"
                      style={{ width: 24, height: 24 }}
                      title="Delete this chat"
                      onClick={() => {
                        setOpen(false)
                        onDelete(c.id)
                      }}
                    >
                      <Trash2 size={13} />
                    </button>
                  </span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
