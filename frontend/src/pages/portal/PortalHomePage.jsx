import { Link } from 'react-router-dom'
import useAuth from '../../auth/useAuth.js'
import PageHeader from '../../components/ui/PageHeader.jsx'

// Landing page of the client portal and the candidate portal; later modules add their sections.
export default function PortalHomePage({ portal }) {
  const { user } = useAuth()
  const base = portal === 'client' ? '/client' : '/portal'
  return (
    <>
      <PageHeader
        title={`Hello, ${user?.full_name || ''}`}
        subtitle={portal === 'client' ? `${user?.company?.name} client portal` : `Your applications at ${user?.company?.name}`}
      />
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {portal === 'candidate' && (
          <Link to="/portal/interviews" className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-300">
            <i className="bi bi-calendar-event text-xl text-indigo-600" aria-hidden="true" />
            <span className="font-medium text-slate-800">My interviews</span>
          </Link>
        )}
        {portal === 'candidate' && (
          <Link to="/portal/offers" className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-300">
            <i className="bi bi-envelope-open text-xl text-indigo-600" aria-hidden="true" />
            <span className="font-medium text-slate-800">My offers</span>
          </Link>
        )}
        {portal === 'candidate' && (
          <Link to="/portal/onboarding" className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-300">
            <i className="bi bi-folder2-open text-xl text-indigo-600" aria-hidden="true" />
            <span className="font-medium text-slate-800">Joining documents</span>
          </Link>
        )}
        {portal === 'candidate' && (
          <Link to="/portal/round2" className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-300">
            <i className="bi bi-code-square text-xl text-indigo-600" aria-hidden="true" />
            <span className="font-medium text-slate-800">Round 2 tests</span>
          </Link>
        )}
        <Link to={`${base}/notifications`} className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-300">
          <i className="bi bi-bell text-xl text-indigo-600" aria-hidden="true" />
          <span className="font-medium text-slate-800">Notifications</span>
        </Link>
      </div>
    </>
  )
}
