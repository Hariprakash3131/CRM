import { Link } from 'react-router-dom'
import useAuth from '../../auth/useAuth.js'
import { STAFF_NAV, visibleNav } from '../../config/navigation.js'
import PageHeader from '../../components/ui/PageHeader.jsx'

// Staff landing page; the Dashboard module replaces the shortcuts with live numbers.
export default function AppHomePage() {
  const { user, can } = useAuth()
  const links = visibleNav(STAFF_NAV, can).flatMap((e) => (e.section ? e.items : []))
  return (
    <>
      <PageHeader title={`Welcome, ${user?.full_name || ''}`} subtitle={(user?.roles || []).join(', ')} />
      {links.length > 0 && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {links.map((l) => (
            <Link key={l.to} to={l.to} className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-300">
              <i className={`bi ${l.icon} text-xl text-indigo-600`} aria-hidden="true" />
              <span className="font-medium text-slate-800">{l.label}</span>
            </Link>
          ))}
        </div>
      )}
    </>
  )
}
