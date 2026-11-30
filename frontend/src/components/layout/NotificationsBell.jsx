import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { listNotifications, markAllNotificationsRead } from '../../api/platform.js'

const POLL_MS = 60000

export default function NotificationsBell({ allLink = '/app/notifications' }) {
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState([])
  const [unread, setUnread] = useState(0)
  const box = useRef(null)

  const load = async () => {
    try {
      const data = await listNotifications({ page_size: 8 })
      setItems(data.results || [])
      setUnread((data.results || []).filter((n) => !n.is_read).length)
    } catch {
      /* the bell stays quiet when the API is unreachable */
    }
  }

  useEffect(() => {
    load()
    const timer = setInterval(load, POLL_MS)
    return () => clearInterval(timer)
  }, [])

  useEffect(() => {
    const onClick = (e) => box.current && !box.current.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])

  const readAll = async () => {
    await markAllNotificationsRead().catch(() => {})
    load()
  }

  return (
    <div className="relative" ref={box}>
      <button
        type="button"
        aria-label={`Notifications${unread ? ` (${unread} unread)` : ''}`}
        onClick={() => setOpen((o) => !o)}
        className="relative rounded-md p-2 text-slate-600 hover:bg-slate-100"
      >
        <i className="bi bi-bell text-lg" aria-hidden="true" />
        {unread > 0 && (
          <span className="absolute top-1 right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] text-white">
            {unread}
          </span>
        )}
      </button>
      {open && (
        <div className="fixed inset-x-2 top-14 z-40 rounded-lg border border-slate-200 bg-white shadow-lg sm:absolute sm:inset-x-auto sm:top-auto sm:right-0 sm:mt-2 sm:w-80">
          <div className="flex items-center justify-between border-b border-slate-100 px-3 py-2">
            <span className="text-sm font-semibold">Notifications</span>
            {unread > 0 && (
              <button type="button" onClick={readAll} className="text-xs text-indigo-600 hover:underline">
                Mark all read
              </button>
            )}
          </div>
          <ul className="max-h-80 overflow-y-auto">
            {items.length === 0 && <li className="px-3 py-6 text-center text-sm text-slate-500">Nothing new</li>}
            {items.map((n) => (
              <li key={n.id} className={`border-b border-slate-100 px-3 py-2 text-sm ${n.is_read ? '' : 'bg-indigo-50/50'}`}>
                <p className="font-medium text-slate-800">{n.title}</p>
                {n.body && <p className="line-clamp-2 text-slate-500">{n.body}</p>}
              </li>
            ))}
          </ul>
          <Link to={allLink} onClick={() => setOpen(false)} className="block px-3 py-2 text-center text-sm text-indigo-600 hover:bg-slate-50">
            See all
          </Link>
        </div>
      )}
    </div>
  )
}
