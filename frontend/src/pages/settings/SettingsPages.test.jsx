import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { vi } from 'vitest'
import * as api from '../../api/platform.js'
import renderWithAuth, { USERS, page } from '../../test/renderWithAuth.jsx'
import CompanySettingsPage from './CompanySettingsPage.jsx'
import IntegrationsPage from './IntegrationsPage.jsx'
import RolesPage from './RolesPage.jsx'
import SubscriptionPage from './SubscriptionPage.jsx'
import TemplatesPage from './TemplatesPage.jsx'
import UsersPage from './UsersPage.jsx'

vi.mock('../../api/platform.js', () => ({
  listUsers: vi.fn(), listRoles: vi.fn(), listTeams: vi.fn(), setUserRoles: vi.fn(),
  deactivateUser: vi.fn(), activateUser: vi.fn(), createUser: vi.fn(),
  listPermissions: vi.fn(), getRolePermissions: vi.fn(), setRolePermissions: vi.fn(), createRole: vi.fn(),
  getCompany: vi.fn(), updateCompany: vi.fn(), getSettings: vi.fn(), saveSettings: vi.fn(),
  listTemplates: vi.fn(), listMessageLogs: vi.fn(), updateTemplate: vi.fn(), previewTemplate: vi.fn(),
  listIntegrations: vi.fn(), updateIntegration: vi.fn(), createIntegration: vi.fn(), testIntegration: vi.fn(),
  getSubscription: vi.fn(), updateSubscription: vi.fn(),
}))

const USER_ROWS = [
  { id: 11, full_name: 'Priya HR', email: 'priya@acme.example.test', user_type: 'staff', roles: ['HR Manager'], is_active: true },
  { id: 12, full_name: 'Old Recruiter', email: 'old@acme.example.test', user_type: 'staff', roles: [], is_active: false },
]

describe('UsersPage', () => {
  beforeEach(() => {
    api.listUsers.mockResolvedValue(page(USER_ROWS))
    api.listRoles.mockResolvedValue(page([{ id: 1, name: 'HR Manager', user_type: 'staff' }]))
  })

  it('lists users with actions for admins', async () => {
    renderWithAuth(<UsersPage />)
    expect(screen.getByRole('status')).toBeInTheDocument()
    expect((await screen.findAllByText('Priya HR')).length).toBeGreaterThan(0)
    expect(screen.getAllByRole('button', { name: 'Deactivate' }).length).toBeGreaterThan(0)
  })

  it('hides edit buttons without settings.update', async () => {
    const viewer = { ...USERS.admin, permissions: { 'settings.read': ['all'] } }
    renderWithAuth(<UsersPage />, { user: viewer })
    await screen.findAllByText('Priya HR')
    expect(screen.queryByRole('button', { name: 'Deactivate' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Add staff user' })).not.toBeInTheDocument()
  })

  it('shows empty and error states', async () => {
    api.listUsers.mockResolvedValueOnce(page([]))
    const { unmount } = renderWithAuth(<UsersPage />)
    expect(await screen.findByText('No users match')).toBeInTheDocument()
    unmount()
    api.listUsers.mockRejectedValueOnce({ message: 'Cannot reach the server.' })
    renderWithAuth(<UsersPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Cannot reach the server.')
  })
})

describe('RolesPage', () => {
  it('shows the permission matrix and saves scopes', async () => {
    api.listRoles.mockResolvedValue(page([{ id: 5, name: 'Recruiter', user_type: 'staff', is_system: true }]))
    api.listPermissions.mockResolvedValue(page([
      { id: 1, module: 'jobs', action: 'read' },
      { id: 2, module: 'jobs', action: 'create' },
    ]))
    api.getRolePermissions.mockResolvedValue({ permissions: [{ permission_id: 1, scope: 'own' }] })
    api.setRolePermissions.mockResolvedValue({})
    renderWithAuth(<RolesPage />)
    const read = await screen.findByLabelText('read')
    await waitFor(() => expect(read).toHaveValue('own'))
    fireEvent.change(screen.getByLabelText('create'), { target: { value: 'all' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save permissions' }))
    await waitFor(() =>
      expect(api.setRolePermissions).toHaveBeenCalledWith(5, [
        { permission_id: 1, scope: 'own' },
        { permission_id: 2, scope: 'all' },
      ]),
    )
  })
})

describe('CompanySettingsPage', () => {
  it('saves only the settings that changed', async () => {
    api.getCompany.mockResolvedValue({ id: 1, name: 'Acme', legal_name: '', timezone: 'Asia/Kolkata' })
    api.getSettings.mockResolvedValue({ 'offer.validity_days': 7, 'screening.blind_mode': false })
    api.updateCompany.mockResolvedValue({})
    api.saveSettings.mockResolvedValue({})
    renderWithAuth(<CompanySettingsPage />)
    const days = await screen.findByLabelText('Offer valid for (days)')
    fireEvent.change(days, { target: { value: '10' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save settings' }))
    await waitFor(() => expect(api.saveSettings).toHaveBeenCalledWith({ 'offer.validity_days': 10 }))
  })

  it('is read-only without settings.update', async () => {
    api.getCompany.mockResolvedValue({ id: 1, name: 'Acme', timezone: 'Asia/Kolkata' })
    api.getSettings.mockResolvedValue({ 'offer.validity_days': 7 })
    renderWithAuth(<CompanySettingsPage />, { user: { ...USERS.admin, permissions: { 'settings.read': ['all'] } } })
    expect(await screen.findByLabelText('Offer valid for (days)')).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Save settings' })).not.toBeInTheDocument()
  })
})

describe('TemplatesPage', () => {
  it('lists templates and sent messages', async () => {
    api.listTemplates.mockResolvedValue(page([{ id: 1, code: 'offer_sent', channel: 'email', language: 'en', subject: 'Your offer', body: 'Hi', is_active: true }]))
    api.listMessageLogs.mockResolvedValue(page([{ id: 9, template_code: 'otp_login', channel: 'email', to_masked: 'a***@x.test', status: 'sent', created_at: '2026-11-30T10:00:00Z' }]))
    renderWithAuth(<TemplatesPage />)
    expect((await screen.findAllByText('offer_sent')).length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('tab', { name: 'Sent messages' }))
    expect((await screen.findAllByText('a***@x.test')).length).toBeGreaterThan(0)
  })
})

describe('IntegrationsPage', () => {
  it('shows every kind with its state, secrets never shown', async () => {
    api.listIntegrations.mockResolvedValue(page([{ id: 3, kind: 'smtp', is_enabled: true, configured_keys: ['host', 'password'], status: 'ok' }]))
    renderWithAuth(<IntegrationsPage />)
    const card = (await screen.findByText('Email (SMTP / Outlook)')).closest('li')
    expect(within(card).getByText('On')).toBeInTheDocument()
    expect(within(card).getByText(/host, password/)).toBeInTheDocument()
    expect(screen.getAllByText('Not set up').length).toBe(7)
  })
})

describe('SubscriptionPage', () => {
  it('shows the plan and saves seats', async () => {
    api.getSubscription.mockResolvedValue({ plan: 'trial', seats: 5, status: 'trial' })
    api.updateSubscription.mockResolvedValue({})
    renderWithAuth(<SubscriptionPage />)
    fireEvent.change(await screen.findByLabelText('Seats'), { target: { value: '12' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.updateSubscription).toHaveBeenCalledWith({ plan: 'trial', seats: 12 }))
  })
})
