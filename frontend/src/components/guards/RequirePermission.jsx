import { Navigate, Outlet } from 'react-router-dom'
import useAuth from '../../auth/useAuth.js'
import { PORTAL_HOME } from '../../auth/permissions.js'

// The route needs one of these permissions (from /auth/me). Missing → back to the portal home.
// This only hides pages; the API checks every request.
export default function RequirePermission({ anyOf, children }) {
  const { user, can } = useAuth()
  const codes = Array.isArray(anyOf) ? anyOf : [anyOf]
  if (!codes.some((code) => can(code))) {
    return <Navigate to={PORTAL_HOME[user?.user_type] || '/login'} replace />
  }
  return children ?? <Outlet />
}
