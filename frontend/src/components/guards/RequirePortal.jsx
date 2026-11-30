import { Navigate, Outlet, useLocation } from 'react-router-dom'
import useAuth from '../../auth/useAuth.js'
import { PORTAL_HOME, PORTAL_LOGIN } from '../../auth/permissions.js'
import Spinner from '../ui/Spinner.jsx'

// Only users of this portal (staff / client / candidate) get in. Not signed in → that portal's
// login; signed in to another portal → home of their own portal.
export default function RequirePortal({ portal, children }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner label="Loading your account" />
      </div>
    )
  }
  if (!user) {
    return <Navigate to={PORTAL_LOGIN[portal]} replace state={{ from: location.pathname }} />
  }
  if (user.user_type !== portal) {
    return <Navigate to={PORTAL_HOME[user.user_type] || '/'} replace />
  }
  return children ?? <Outlet />
}
