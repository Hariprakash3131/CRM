import { screen } from '@testing-library/react'
import { Route, Routes, useLocation } from 'react-router-dom'
import { vi } from 'vitest'
import RequirePermission from './components/guards/RequirePermission.jsx'
import RequirePortal from './components/guards/RequirePortal.jsx'
import renderWithAuth, { USERS, authValue } from './test/renderWithAuth.jsx'

vi.mock('./api/platform.js', () => ({}))

function Where() {
  return <p>at {useLocation().pathname}</p>
}

const tree = (
  <Routes>
    <Route path="/app" element={<RequirePortal portal="staff" />}>
      <Route index element={<Where />} />
      <Route element={<RequirePermission anyOf="settings.read" />}>
        <Route path="settings/users" element={<p>users page</p>} />
      </Route>
    </Route>
    <Route path="/portal" element={<RequirePortal portal="candidate" />}>
      <Route index element={<Where />} />
    </Route>
    <Route path="/client" element={<Where />} />
    <Route path="/login" element={<Where />} />
    <Route path="/portal/login" element={<Where />} />
  </Routes>
)

describe('route guards', () => {
  it('lets an admin open a settings page', () => {
    renderWithAuth(tree, { user: USERS.admin, route: '/app/settings/users' })
    expect(screen.getByText('users page')).toBeInTheDocument()
  })

  it('sends a recruiter without settings.read back to /app', () => {
    renderWithAuth(tree, { user: USERS.recruiter, route: '/app/settings/users' })
    expect(screen.getByText('at /app')).toBeInTheDocument()
  })

  it('sends a candidate who opens a staff page to the candidate portal', () => {
    renderWithAuth(tree, { user: USERS.candidate, route: '/app/settings/users' })
    expect(screen.getByText('at /portal')).toBeInTheDocument()
  })

  it('sends a client to the client portal', () => {
    renderWithAuth(tree, { user: USERS.client, route: '/app' })
    expect(screen.getByText('at /client')).toBeInTheDocument()
  })

  it('sends staff away from the candidate portal', () => {
    renderWithAuth(tree, { user: USERS.admin, route: '/portal' })
    expect(screen.getByText('at /app')).toBeInTheDocument()
  })

  it('asks signed-out visitors to log in to the right portal', () => {
    renderWithAuth(tree, { auth: authValue(null), route: '/portal' })
    expect(screen.getByText('at /portal/login')).toBeInTheDocument()
  })
})
