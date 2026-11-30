// Permission helpers. The permission map comes from GET /auth/me: { "jobs.read": ["own"], ... }.
// The frontend only hides what the user cannot do; the API enforces every rule.

export function can(user, code) {
  if (!user?.permissions) return false
  return (user.permissions[code] || []).length > 0
}

export function canAny(user, codes) {
  return codes.some((code) => can(user, code))
}

// Where each portal lives (guards send wrong-portal users home).
export const PORTAL_HOME = { staff: '/app', client: '/client', candidate: '/portal' }
export const PORTAL_LOGIN = { staff: '/login', client: '/client/login', candidate: '/portal/login' }
