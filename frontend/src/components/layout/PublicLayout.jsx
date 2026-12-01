import { Outlet } from 'react-router-dom'
import CareersChat from '../chat/CareersChat.jsx'

// Login pages and the public career site.
export default function PublicLayout() {
  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <header className="flex h-14 items-center border-b border-slate-200 bg-white px-4 font-semibold text-indigo-700">
        <i className="bi bi-briefcase mr-2" aria-hidden="true" /> Hiring CRM
      </header>
      <main className="flex flex-1 justify-center px-3 py-8">
        <Outlet />
      </main>
      <CareersChat />
    </div>
  )
}
