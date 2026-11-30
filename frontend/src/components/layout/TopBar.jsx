import { useNavigate } from 'react-router-dom'
import useAuth from '../../auth/useAuth.js'
import { PORTAL_LOGIN } from '../../auth/permissions.js'
import NotificationsBell from './NotificationsBell.jsx'

export default function TopBar({ onMenu, notificationsLink }) {
  const { user, signOut } = useAuth()
  const navigate = useNavigate()
  const logout = async () => {
    const portal = user?.user_type
    await signOut()
    navigate(PORTAL_LOGIN[portal] || '/login', { replace: true })
  }
  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-slate-200 bg-white px-3 sm:px-5">
      {onMenu && (
        <button
          type="button"
          aria-label="Open menu"
          onClick={onMenu}
          className="rounded-md p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
        >
          <i className="bi bi-list text-xl" aria-hidden="true" />
        </button>
      )}
      <span className="truncate font-semibold text-slate-900">{user?.company?.name}</span>
      <div className="ml-auto flex items-center gap-1">
        <NotificationsBell allLink={notificationsLink} />
        <span className="hidden max-w-40 truncate px-2 text-sm text-slate-600 sm:inline">{user?.full_name}</span>
        <button
          type="button"
          onClick={logout}
          className="rounded-md p-2 text-slate-600 hover:bg-slate-100"
          aria-label="Sign out"
        >
          <i className="bi bi-box-arrow-right text-lg" aria-hidden="true" />
        </button>
      </div>
    </header>
  )
}
