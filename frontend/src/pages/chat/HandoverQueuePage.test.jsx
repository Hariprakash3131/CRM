import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { vi } from 'vitest'
import * as api from '../../api/chat.js'
import App from '../../App.jsx'
import renderWithAuth, { USERS, page } from '../../test/renderWithAuth.jsx'
import HandoverQueuePage from './HandoverQueuePage.jsx'

vi.mock('../../api/chat.js', () => ({
  listHandovers: vi.fn(), getHandover: vi.fn(), takeHandover: vi.fn(), replyHandover: vi.fn(), releaseHandover: vi.fn(),
}))
vi.mock('../../api/platform.js', () => ({ listNotifications: vi.fn(async () => ({ count: 0, next: null, previous: null, results: [] })) }))

const REC = { ...USERS.recruiter, permissions: { 'candidates.update': ['own'], 'candidates.read': ['own'] } }
const ROW = {
  id: 7, channel: 'whatsapp', language: 'ta', state: 'handed_over', name: 'Meera (fictional)', candidate: 180, application: null,
  job: 22, job_title: 'Python Developer', handed_over_to: null, handed_over_to_name: null, handed_over_at: '2026-12-01T10:00:00Z',
  last_message_at: '2026-12-01T10:05:00Z', last_message: 'Can I talk to a person?',
}
const DETAIL = {
  ...ROW, answers: { education: 'B.E.', expected_ctc: '9 LPA' },
  messages: [{ id: 1, direction: 'out', text: 'What is your expected CTC?' }, { id: 2, direction: 'in', text: 'Can I talk to a person?' }],
}

beforeEach(() => vi.clearAllMocks())

describe('HandoverQueuePage', () => {
  it('lists waiting chats, opens one with the collected answers, takes, replies and gives it back', async () => {
    api.listHandovers.mockResolvedValue(page([ROW]))
    api.getHandover.mockResolvedValueOnce(DETAIL).mockResolvedValue({ ...DETAIL, handed_over_to: REC.id, handed_over_to_name: 'Ravi Recruiter' })
    api.takeHandover.mockResolvedValue({})
    api.replyHandover.mockResolvedValue({ id: 3 })
    api.releaseHandover.mockResolvedValue({})
    renderWithAuth(<HandoverQueuePage />, { user: REC })
    expect(api.listHandovers).toHaveBeenCalledWith({ state: 'handed_over', page_size: 50 })
    fireEvent.click(await screen.findByRole('button', { name: /Meera \(fictional\)/ }))
    expect(await screen.findByText('9 LPA')).toBeInTheDocument()
    expect(screen.getAllByText('Can I talk to a person?').length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', { name: 'Take chat' }))
    await waitFor(() => expect(api.takeHandover).toHaveBeenCalledWith(7))
    fireEvent.change(screen.getByLabelText('Reply'), { target: { value: 'Hi Meera, I am Ravi from Acme.' } })
    fireEvent.click(screen.getByRole('button', { name: /Send/ }))
    await waitFor(() => expect(api.replyHandover).toHaveBeenCalledWith(7, 'Hi Meera, I am Ravi from Acme.'))
    fireEvent.click(screen.getByRole('button', { name: 'Give back to bot' }))
    await waitFor(() => expect(api.releaseHandover).toHaveBeenCalledWith(7))
  })

  it('filters by state and shows an empty state', async () => {
    api.listHandovers.mockResolvedValue(page([]))
    renderWithAuth(<HandoverQueuePage />, { user: REC })
    expect(await screen.findByText('Nobody is waiting for a recruiter.')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Chat state'), { target: { value: 'completed' } })
    await waitFor(() => expect(api.listHandovers).toHaveBeenLastCalledWith({ state: 'completed', page_size: 50 }))
  })

  it('shows an error state', async () => {
    api.listHandovers.mockRejectedValue({ message: 'Server error' })
    renderWithAuth(<HandoverQueuePage />, { user: REC })
    expect(await screen.findByRole('alert')).toHaveTextContent('Server error')
  })
})

describe('handover queue guard (full app)', () => {
  it('needs candidates.update', async () => {
    renderWithAuth(<App />, { user: USERS.recruiter, route: '/app/chat/handovers' })
    expect(await screen.findByText(/Welcome, Ravi Recruiter/)).toBeInTheDocument()
    expect(within(document.body).queryByText('Chat handovers', { selector: 'h1' })).not.toBeInTheDocument()
  })
})
