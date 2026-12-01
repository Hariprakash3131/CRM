import { Outlet, useLocation } from 'react-router-dom'
import useAuth from '../../auth/useAuth.js'
import ChatWidget from '../chat/ChatWidget.jsx'
import TopBar from './TopBar.jsx'

// Client portal and candidate portal: one column, no sidebar.
// No chat during the AI interview or a Round 2 test (it would cover the page, and typing in it
// would be logged as test activity).
const NO_CHAT = [/^\/portal\/ai-interview\//, /^\/portal\/round2\/\d+/]

export default function PortalLayout({ notificationsLink }) {
  const { user } = useAuth()
  const { pathname } = useLocation()
  const chat = user?.user_type === 'candidate' && !NO_CHAT.some((re) => re.test(pathname))
  return (
    <div className="min-h-screen bg-slate-50">
      <TopBar notificationsLink={notificationsLink} />
      <main className="mx-auto max-w-4xl px-3 py-5 sm:px-6">
        <Outlet />
      </main>
      {chat && <ChatWidget company={user.company?.slug} />}
    </div>
  )
}
