import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import AuthContext from '../auth/AuthContext.js'
import { can } from '../auth/permissions.js'
import ToastProvider from '../components/toast/ToastProvider.jsx'

// Fictional users for tests (permission maps as /auth/me returns them).
const all = ['all']
export const USERS = {
  admin: {
    id: 1,
    full_name: 'Asha Admin',
    user_type: 'staff',
    company: { id: 1, name: 'Acme Staffing (fictional)', slug: 'acme' },
    roles: ['Admin'],
    permissions: {
      'settings.read': all, 'settings.update': all, 'settings.create': all,
      'messages.read': all, 'messages.update': all, 'audit.read': all,
    },
  },
  recruiter: {
    id: 2,
    full_name: 'Ravi Recruiter',
    user_type: 'staff',
    company: { id: 1, name: 'Acme Staffing (fictional)', slug: 'acme' },
    roles: ['Recruiter'],
    permissions: { 'jobs.read': ['own'], 'messages.read': all },
  },
  client: {
    id: 3, full_name: 'Cara Client', user_type: 'client', roles: ['Client'],
    company: { id: 1, name: 'Acme Staffing (fictional)', slug: 'acme' }, permissions: { 'jobs.read': ['assigned'] },
  },
  candidate: {
    id: 4, full_name: 'Kavya Candidate', user_type: 'candidate', roles: ['Candidate'],
    company: { id: 1, name: 'Acme Staffing (fictional)', slug: 'acme' }, permissions: { 'jobs.read': all },
  },
}

export function authValue(user, extra = {}) {
  return {
    user,
    loading: false,
    can: (code) => can(user, code),
    refreshMe: async () => user,
    signIn: () => {},
    signOut: async () => {},
    ...extra,
  }
}

export default function renderWithAuth(ui, { user = USERS.admin, route = '/', auth } = {}) {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <AuthContext.Provider value={auth || authValue(user)}>
        <ToastProvider>{ui}</ToastProvider>
      </AuthContext.Provider>
    </MemoryRouter>,
  )
}

export const page = (results, count = results.length) => ({ count, next: null, previous: null, results })
