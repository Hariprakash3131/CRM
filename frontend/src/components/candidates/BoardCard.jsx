import { useState } from 'react'
import { Link } from 'react-router-dom'
import StatusBadge from '../ui/StatusBadge.jsx'

// One application on the shortlist board. Drag with a mouse (native HTML5), or use the
// "Move" menu, which also works on phones and with a keyboard.
export default function BoardCard({ app, targets, onMove }) {
  const [open, setOpen] = useState(false)
  return (
    <li
      draggable={targets.length > 0}
      onDragStart={(e) => {
        e.dataTransfer.setData('text/plain', String(app.id))
        e.dataTransfer.effectAllowed = 'move'
      }}
      className={`relative rounded-md border border-slate-200 bg-white p-3 shadow-sm ${targets.length ? 'cursor-grab active:cursor-grabbing' : ''}`}
    >
      <Link to={`/app/candidates/${app.candidate}`} className="block font-medium break-words text-slate-900 hover:text-indigo-700">
        {app.candidate_name}
      </Link>
      <div className="mt-2 flex items-center justify-between gap-2">
        <StatusBadge status={app.status} />
        {targets.length > 0 && (
          <button
            type="button"
            aria-haspopup="menu"
            aria-expanded={open}
            aria-label={`Move ${app.candidate_name}`}
            onClick={() => setOpen((o) => !o)}
            className="min-h-9 rounded px-2 text-sm text-slate-600 hover:bg-slate-100"
          >
            Move <i className="bi bi-chevron-down" aria-hidden="true" />
          </button>
        )}
      </div>
      {open && (
        <ul role="menu" className="absolute right-2 z-10 mt-1 w-44 rounded-md border border-slate-200 bg-white py-1 shadow-lg">
          {targets.map((col) => (
            <li key={col.key}>
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setOpen(false)
                  onMove(app, col)
                }}
                className="block min-h-10 w-full px-3 text-left text-sm hover:bg-slate-50"
              >
                {col.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}
