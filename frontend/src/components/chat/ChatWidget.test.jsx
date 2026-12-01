import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { vi } from 'vitest'
import * as api from '../../api/chat.js'
import App from '../../App.jsx'
import { POLL_MS } from '../../config/chat.js'
import renderWithAuth, { USERS, authValue } from '../../test/renderWithAuth.jsx'
import ChatWidget from './ChatWidget.jsx'

vi.mock('../../api/chat.js', () => ({
  startChat: vi.fn(), chatMessages: vi.fn(), sendChat: vi.fn(), sendChatCv: vi.fn(), setChatLanguage: vi.fn(),
}))
vi.mock('../../api/jobs.js', () => ({ listPublicJobs: vi.fn(async () => ({ count: 0, next: null, previous: null, results: [] })), getPublicJob: vi.fn() }))
vi.mock('../../api/platform.js', () => ({ listNotifications: vi.fn(async () => ({ count: 0, next: null, previous: null, results: [] })) }))

const STATE = { id: 7, language: 'en', state: 'active', current_slot: 'education', replies: [] }
const M = (id, direction, text) => ({ id, direction, text, created_at: '2026-12-01T10:00:00Z' })

beforeEach(() => {
  vi.clearAllMocks()
  sessionStorage.clear()
})

describe('ChatWidget', () => {
  it('starts with consent and language, then sends a message and shows the bot reply', async () => {
    api.startChat.mockResolvedValue({ ...STATE, token: 'tok', replies: ['Hello!'] })
    api.chatMessages.mockResolvedValueOnce([M(1, 'out', 'Hello! What is your highest qualification?')])
      .mockResolvedValue([M(1, 'out', 'Hello! What is your highest qualification?'), M(2, 'in', 'B.E. Computer Science'), M(3, 'out', 'How many years of experience do you have?')])
    api.sendChat.mockResolvedValue({ ...STATE, current_slot: 'experience', replies: ['How many years…'] })
    renderWithAuth(<ChatWidget company="acme-demo" job="python-developer" />, { auth: authValue(null) })
    fireEvent.click(screen.getByRole('button', { name: 'Open chat' }))
    const dialog = screen.getByRole('dialog', { name: 'Hiring assistant chat' })
    fireEvent.change(within(dialog).getByLabelText('Language'), { target: { value: 'ta' } })
    fireEvent.click(within(dialog).getByLabelText(/details I share here are used for hiring/))
    fireEvent.click(within(dialog).getByRole('button', { name: /Start chat/ }))
    await waitFor(() => expect(api.startChat).toHaveBeenCalledWith({ company: 'acme-demo', job: 'python-developer', language: 'ta', consent: true }))
    expect(await screen.findByText('Hello! What is your highest qualification?')).toBeInTheDocument()
    expect(JSON.parse(sessionStorage.getItem('crm.chat.acme-demo'))).toEqual(expect.objectContaining({ id: 7, token: 'tok' }))
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'B.E. Computer Science' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(api.sendChat).toHaveBeenCalledWith(7, 'tok', 'B.E. Computer Science'))
    expect(await screen.findByText('How many years of experience do you have?')).toBeInTheDocument()
  })

  it('resumes a saved chat, sends a CV when asked and refuses other files', async () => {
    sessionStorage.setItem('crm.chat.acme-demo', JSON.stringify({ id: 7, token: 'tok', language: 'en', state: 'active', current_slot: 'cv' }))
    api.chatMessages.mockResolvedValue([M(1, 'out', 'Please send your CV.')])
    api.sendChatCv.mockResolvedValue({ ...STATE, state: 'completed', current_slot: '' })
    renderWithAuth(<ChatWidget company="acme-demo" />, { auth: authValue(null) })
    fireEvent.click(screen.getByRole('button', { name: 'Open chat' }))
    expect(await screen.findByText('Please send your CV.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Send your CV' })).toHaveTextContent('CV')
    const input = screen.getByRole('dialog').querySelector('input[type=file]')
    fireEvent.change(input, { target: { files: [new File(['x'], 'photo.png')] } })
    expect(screen.getByRole('alert')).toHaveTextContent('Send your CV as a PDF or Word file.')
    const cv = new File(['%PDF'], 'meera-cv.pdf', { type: 'application/pdf' })
    fireEvent.change(input, { target: { files: [cv] } })
    await waitFor(() => expect(api.sendChatCv).toHaveBeenCalledWith(7, 'tok', cv))
  })

  it('switches language and polls while a recruiter answers', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    sessionStorage.setItem('crm.chat.acme-demo', JSON.stringify({ id: 7, token: 'tok', language: 'en', state: 'handed_over', current_slot: '' }))
    api.chatMessages.mockResolvedValue([M(1, 'out', 'A recruiter will reply.')])
    api.setChatLanguage.mockResolvedValue({ ...STATE, language: 'hi', state: 'handed_over' })
    renderWithAuth(<ChatWidget company="acme-demo" />, { auth: authValue(null) })
    fireEvent.click(screen.getByRole('button', { name: 'Open chat' }))
    expect(await screen.findByText(/A recruiter has joined this chat/)).toBeInTheDocument()
    const calls = api.chatMessages.mock.calls.length
    await act(async () => vi.advanceTimersByTimeAsync(POLL_MS + 50))
    await waitFor(() => expect(api.chatMessages.mock.calls.length).toBeGreaterThan(calls))
    fireEvent.change(screen.getByLabelText('Chat language'), { target: { value: 'hi' } })
    await waitFor(() => expect(api.setChatLanguage).toHaveBeenCalledWith(7, 'tok', 'hi'))
    vi.useRealTimers()
  })

  it('starts over when the saved chat is no longer valid', async () => {
    sessionStorage.setItem('crm.chat.acme-demo', JSON.stringify({ id: 7, token: 'old', language: 'en', state: 'active', current_slot: '' }))
    api.chatMessages.mockRejectedValue({ status: 404, message: 'Not found.' })
    renderWithAuth(<ChatWidget company="acme-demo" />, { auth: authValue(null) })
    fireEvent.click(screen.getByRole('button', { name: 'Open chat' }))
    expect(await screen.findByRole('button', { name: /Start chat/ })).toBeInTheDocument()
    expect(sessionStorage.getItem('crm.chat.acme-demo')).toBeNull()
  })
})

describe('where the widget appears', () => {
  it('is on the career site but not on the login page', async () => {
    const { unmount } = renderWithAuth(<App />, { auth: authValue(null), route: '/careers/acme-demo' })
    expect(await screen.findByRole('button', { name: 'Open chat' })).toBeInTheDocument()
    unmount()
    renderWithAuth(<App />, { auth: authValue(null), route: '/login' })
    expect(screen.queryByRole('button', { name: 'Open chat' })).not.toBeInTheDocument()
  })

  it('is in the candidate portal, not during the AI interview, and not for staff', async () => {
    const a = renderWithAuth(<App />, { user: USERS.candidate, route: '/portal' })
    expect(await screen.findByRole('button', { name: 'Open chat' })).toBeInTheDocument()
    a.unmount()
    const b = renderWithAuth(<App />, { user: USERS.candidate, route: '/portal/ai-interview/41' })
    await screen.findByText(/Acme Staffing/)
    expect(screen.queryByRole('button', { name: 'Open chat' })).not.toBeInTheDocument()
    b.unmount()
    renderWithAuth(<App />, { user: USERS.admin, route: '/app' })
    await screen.findByText(/Welcome/)
    expect(screen.queryByRole('button', { name: 'Open chat' })).not.toBeInTheDocument()
  })
})

