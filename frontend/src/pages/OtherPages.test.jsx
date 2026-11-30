import { fireEvent, screen, waitFor } from '@testing-library/react'
import { vi } from 'vitest'
import * as api from '../api/platform.js'
import renderWithAuth, { USERS, page } from '../test/renderWithAuth.jsx'
import AppHomePage from './app/AppHomePage.jsx'
import AuditLogPage from './AuditLogPage.jsx'
import NotificationsPage from './NotificationsPage.jsx'
import PortalHomePage from './portal/PortalHomePage.jsx'

vi.mock('../api/platform.js', () => ({
  listAuditLogs: vi.fn(),
  listNotifications: vi.fn(),
  markNotificationRead: vi.fn(),
  markAllNotificationsRead: vi.fn(),
}))

describe('AuditLogPage', () => {
  it('lists entries and filters by action', async () => {
    api.listAuditLogs.mockResolvedValue(page([{ id: 1, action: 'screening.override', actor_name: 'Priya', object_type: 'screeningresult', object_id: '7', reason: 'Portfolio', created_at: '2026-11-30T09:00:00Z' }]))
    renderWithAuth(<AuditLogPage />)
    expect((await screen.findAllByText('screening.override')).length).toBeGreaterThan(0)
    fireEvent.change(screen.getByLabelText('Action'), { target: { value: 'offer.approved' } })
    await waitFor(() => expect(api.listAuditLogs).toHaveBeenLastCalledWith({ action: 'offer.approved', page: 1 }))
  })

  it('shows an empty state', async () => {
    api.listAuditLogs.mockResolvedValue(page([]))
    renderWithAuth(<AuditLogPage />)
    expect(await screen.findByText('No audit entries')).toBeInTheDocument()
  })
})

describe('NotificationsPage', () => {
  it('lists notifications and marks all read', async () => {
    api.listNotifications.mockResolvedValue(page([{ id: 1, title: 'Offer accepted', body: 'Kavya', is_read: false, created_at: '2026-11-30T09:00:00Z' }]))
    api.markAllNotificationsRead.mockResolvedValue({})
    renderWithAuth(<NotificationsPage />, { user: USERS.candidate })
    expect(await screen.findByText('Offer accepted')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Mark all read' }))
    await waitFor(() => expect(api.markAllNotificationsRead).toHaveBeenCalled())
  })

  it('shows an error with retry', async () => {
    api.listNotifications.mockRejectedValue({ message: 'Server error' })
    renderWithAuth(<NotificationsPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Server error')
  })
})

describe('home pages', () => {
  it('staff home shows only what the role may open', () => {
    renderWithAuth(<AppHomePage />, { user: USERS.recruiter })
    expect(screen.getByText(/Welcome, Ravi Recruiter/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Message templates' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Users' })).not.toBeInTheDocument()
  })

  it('portal home greets the candidate', () => {
    renderWithAuth(<PortalHomePage portal="candidate" />, { user: USERS.candidate })
    expect(screen.getByText(/Hello, Kavya Candidate/)).toBeInTheDocument()
  })
})
