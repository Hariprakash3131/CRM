import { Outlet } from 'react-router-dom'
import TopBar from './TopBar.jsx'

// Client portal and candidate portal: one column, no sidebar.
export default function PortalLayout({ notificationsLink }) {
  return (
    <div className="min-h-screen bg-slate-50">
      <TopBar notificationsLink={notificationsLink} />
      <main className="mx-auto max-w-4xl px-3 py-5 sm:px-6">
        <Outlet />
      </main>
    </div>
  )
}
