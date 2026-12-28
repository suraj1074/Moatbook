import { ChevronDown, ChevronRight, FilePen } from 'lucide-react'
import { useState } from 'react'
import type { FileEdit } from '../types'
import { Diff } from './Diff'

interface Props {
  edit: FileEdit
  onOpen: (path: string) => void
}

/** Read-only record of a change the AI already wrote to a file. */
export function EditCard({ edit, onOpen }: Props) {
  const [open, setOpen] = useState(false)
  const name = edit.path.split('/').pop()
  return (
    <div className="edit-card">
      <div
        className="edit-head"
        role="button"
        tabIndex={0}
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && setOpen((o) => !o)}
        title="Show or hide the diff"
      >
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <span className="edit-title">
          <FilePen size={14} />
          {edit.created ? 'Created ' : edit.new_version ? 'New version: ' : 'Edited '}
          <button
            onClick={(e) => {
              e.stopPropagation()
              onOpen(edit.path)
            }}
          >
            {name}
          </button>
        </span>
        {edit.new_version && <span className="badge">new version</span>}
        <span className="add-n">+{edit.additions}</span>
        <span className="del-n">−{edit.deletions}</span>
        <span className="edit-summary">{edit.summary}</span>
      </div>
      {open && <Diff text={edit.diff} />}
      {open && edit.archived && <div className="edit-note">Previous version archived as {edit.archived}</div>}
    </div>
  )
}
