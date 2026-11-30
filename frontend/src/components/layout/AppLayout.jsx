import { useState } from 'react'
import { Outlet } from 'react-router-dom'
import Sidebar from './Sidebar.jsx'
import TopBar from './TopBar.jsx'

// Staff app: fixed sidebar on large screens, slide-in drawer on phones and tablets.
export default function AppLayout() {
  const [drawer, setDrawer] = useState(false)
  return (
    <div className="min-h-screen bg-slate-50">
      <aside className="fixed inset-y-0 left-0 hidden w-60 border-r border-slate-200 bg-white lg:block">
        <div className="flex h-14 items-center border-b border-slate-200 px-5 font-semibold text-indigo-700">
          <i className="bi bi-briefcase mr-2" aria-hidden="true" /> Hiring CRM
        </div>
        <Sidebar />
      </aside>
      {drawer && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setDrawer(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 max-w-[85vw] overflow-y-auto bg-white shadow-xl">
            <div className="flex h-14 items-center justify-between border-b border-slate-200 px-4">
              <span className="font-semibold text-indigo-700">Hiring CRM</span>
              <button type="button" aria-label="Close menu" onClick={() => setDrawer(false)} className="rounded p-2 hover:bg-slate-100">
                <i className="bi bi-x-lg" aria-hidden="true" />
              </button>
            </div>
            <Sidebar onNavigate={() => setDrawer(false)} />
          </aside>
        </div>
      )}
      <div className="lg:pl-60">
        <TopBar onMenu={() => setDrawer(true)} />
        <main className="mx-auto max-w-6xl px-3 py-5 sm:px-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
