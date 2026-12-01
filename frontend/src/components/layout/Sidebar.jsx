import { NavLink } from 'react-router-dom'
import useAuth from '../../auth/useAuth.js'
import { STAFF_NAV, visibleNav } from '../../config/navigation.js'

const link = ({ isActive }) =>
  `flex min-h-10 items-center gap-3 rounded-md px-3 py-2 text-sm ${
    isActive ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-slate-600 hover:bg-slate-100'
  }`

export default function Sidebar({ onNavigate }) {
  const { can } = useAuth()
  const nav = visibleNav(STAFF_NAV, can)
  return (
    <nav aria-label="Main" className="flex flex-col gap-1 p-3">
      {nav.map((entry) =>
        entry.section ? (
          <div key={entry.section} className="mt-4">
            <p className="px-3 pb-1 text-xs font-semibold tracking-wide text-slate-400 uppercase">
              {entry.section}
            </p>
            {entry.items.map((item) => (
              <NavLink key={item.to} to={item.to} end={item.end} className={link} onClick={onNavigate}>
                <i className={`bi ${item.icon}`} aria-hidden="true" />
                {item.label}
              </NavLink>
            ))}
          </div>
        ) : (
          <NavLink key={entry.to} to={entry.to} end={entry.end} className={link} onClick={onNavigate}>
            <i className={`bi ${entry.icon}`} aria-hidden="true" />
            {entry.label}
          </NavLink>
        ),
      )}
    </nav>
  )
}
