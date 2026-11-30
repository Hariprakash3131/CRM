import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import * as api from '../../api/interviews.js'
import * as media from '../../proctoring/media.js'
import * as speech from '../../interview/speech.js'
import renderWithAuth, { USERS, page } from '../../test/renderWithAuth.jsx'
import AIInterviewPage from './AIInterviewPage.jsx'
import MyInterviewsPage from './MyInterviewsPage.jsx'
import SlotPickerPage from './SlotPickerPage.jsx'

vi.mock('../../api/interviews.js', () => ({
  listMyInterviews: vi.fn(), listFreeSlots: vi.fn(), bookSlot: vi.fn(), rescheduleOnce: vi.fn(),
  getAIState: vi.fn(), startAI: vi.fn(), answerAI: vi.fn(), finishAI: vi.fn(),
}))
vi.mock('../../proctoring/media.js', async (orig) => ({ ...(await orig()), getCameraAndMic: vi.fn() }))
const captions = { push: null }
vi.mock('../../interview/speech.js', () => ({
  speak: vi.fn(async () => 'browser'),
  stopSpeaking: vi.fn(),
  canListen: vi.fn(() => true),
  listen: vi.fn((onText) => { captions.push = onText; return vi.fn() }),
}))
const rec = { stopAndUpload: vi.fn(async () => ({ id: 5 })), cancel: vi.fn() }
vi.mock('../../interview/sessionRecorder.js', () => ({ startSessionRecording: vi.fn(() => rec) }))

const track = () => ({ readyState: 'live', stop: vi.fn() })
const stream = () => { const t = [track(), track()]; return { getTracks: () => t, getVideoTracks: () => [t[0]], getAudioTracks: () => [t[1]] } }

const ITV = { id: 41, round: 'round1', kind: 'ai', status: 'pending_slot', job_title: 'Python Developer', scheduled_at: null, duration_min: 30, reschedule_count: 0, meeting_link: '' }
const SLOTS = [
  { id: 9, start_at: '2026-12-02T04:30:00Z', end_at: '2026-12-02T05:00:00Z' },
  { id: 10, start_at: '2026-12-02T05:30:00Z', end_at: '2026-12-02T06:00:00Z' },
]
const LOBBY = { interview_id: 41, status: 'scheduled', duration_min: 30, seconds_left: null, answered: 0, total: 8, recording_allowed: false, question: null, result: null }
const LIVE = { ...LOBBY, status: 'in_progress', seconds_left: 1700, recording_allowed: true, question: { id: 101, text: 'Tell us about a Django project you built.', topic: 'cv', follow_up: false } }

const at = (route, path, element) =>
  renderWithAuth(<Routes><Route path={path} element={element} /></Routes>, { user: USERS.candidate, route })

beforeEach(() => {
  vi.clearAllMocks()
  media.getCameraAndMic.mockImplementation(async () => stream())
})

describe('MyInterviewsPage', () => {
  it('shows the next step for each interview', async () => {
    api.listMyInterviews.mockResolvedValue(page([
      ITV,
      { ...ITV, id: 42, status: 'scheduled', scheduled_at: '2026-12-02T04:30:00Z' },
      { ...ITV, id: 43, round: 'hr', kind: 'human', status: 'scheduled', scheduled_at: '2026-12-04T04:30:00Z', reschedule_count: 1, meeting_link: 'https://teams.example.test/meet/x' },
    ]))
    renderWithAuth(<MyInterviewsPage />, { user: USERS.candidate })
    expect(await screen.findByRole('link', { name: /Choose a time/ })).toHaveAttribute('href', '/portal/interviews/41/slots')
    expect(screen.getByRole('link', { name: /Join AI interview/ })).toHaveAttribute('href', '/portal/ai-interview/42')
    expect(screen.getAllByRole('link', { name: /Change time/ })).toHaveLength(1) // HR one was already moved once
    expect(screen.getByRole('link', { name: /Join meeting/ })).toHaveAttribute('href', 'https://teams.example.test/meet/x')
  })

  it('shows an empty state', async () => {
    api.listMyInterviews.mockResolvedValue(page([]))
    renderWithAuth(<MyInterviewsPage />, { user: USERS.candidate })
    expect(await screen.findByText('No interviews yet')).toBeInTheDocument()
  })
})

describe('SlotPickerPage', () => {
  it('books a free slot', async () => {
    api.listMyInterviews.mockResolvedValue(page([ITV]))
    api.listFreeSlots.mockResolvedValue(SLOTS)
    api.bookSlot.mockResolvedValue({ ...ITV, status: 'scheduled', scheduled_at: SLOTS[1].start_at })
    at('/portal/interviews/41/slots', '/portal/interviews/:id/slots', <SlotPickerPage />)
    const book = await screen.findByRole('button', { name: 'Book this time' })
    expect(book).toBeDisabled()
    fireEvent.click(screen.getAllByRole('radio')[1])
    fireEvent.click(book)
    await waitFor(() => expect(api.bookSlot).toHaveBeenCalledWith('41', 10))
    expect(await screen.findByRole('heading', { name: 'Interview booked' })).toBeInTheDocument()
  })

  it('reschedules once and refreshes slots when one was just taken', async () => {
    api.listMyInterviews.mockResolvedValue(page([{ ...ITV, status: 'scheduled', scheduled_at: SLOTS[0].start_at }]))
    api.listFreeSlots.mockResolvedValue(SLOTS)
    api.rescheduleOnce.mockRejectedValue({ code: 'slot_taken', message: 'That slot is no longer free.' })
    at('/portal/interviews/41/slots', '/portal/interviews/:id/slots', <SlotPickerPage />)
    expect(await screen.findByText('You can change the time only once.')).toBeInTheDocument()
    fireEvent.click(screen.getAllByRole('radio')[1])
    fireEvent.click(screen.getByRole('button', { name: 'Move my interview' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Someone just took that time.')
    await waitFor(() => expect(api.listFreeSlots).toHaveBeenCalledTimes(2))
  })

  it('refuses a second reschedule', async () => {
    api.listMyInterviews.mockResolvedValue(page([{ ...ITV, status: 'rescheduled', scheduled_at: SLOTS[0].start_at, reschedule_count: 1 }]))
    api.listFreeSlots.mockResolvedValue(SLOTS)
    at('/portal/interviews/41/slots', '/portal/interviews/:id/slots', <SlotPickerPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('already changed this interview once')
  })
})

describe('AIInterviewPage', () => {
  it('starts with consent, reads the question, captions the answer, scores it and finishes with the recording', async () => {
    api.getAIState.mockResolvedValueOnce(LOBBY).mockResolvedValue({ ...LIVE, question: null })
    api.startAI.mockResolvedValue(LIVE)
    api.answerAI.mockResolvedValue({ ...LIVE, answered: 1, question: null })
    api.finishAI.mockResolvedValue({ ...LIVE, status: 'completed', question: null, result: 'pass' })
    at('/portal/ai-interview/41', '/portal/ai-interview/:id', <AIInterviewPage />)

    const start = await screen.findByRole('button', { name: /Start interview/ })
    expect(start).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: /Turn on camera/ }))
    fireEvent.click(await screen.findByLabelText(/I agree that this interview is recorded/))
    await waitFor(() => expect(start).toBeEnabled())
    fireEvent.click(start)
    await waitFor(() => expect(api.startAI).toHaveBeenCalledWith('41', true))
    expect(await screen.findByText('Tell us about a Django project you built.')).toBeInTheDocument()
    expect(speech.speak).toHaveBeenCalledWith('Tell us about a Django project you built.')

    fireEvent.click(screen.getByRole('button', { name: /Start answering/ }))
    act(() => captions.push('I built a hiring portal with Django REST Framework.', ' and Celery'))
    expect(screen.getByText(/and Celery/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Stop/ }))
    expect(screen.getByLabelText(/Your answer/)).toHaveValue('I built a hiring portal with Django REST Framework.')
    fireEvent.click(screen.getByRole('button', { name: /Send answer/ }))
    await waitFor(() => expect(api.answerAI).toHaveBeenCalledWith('41', 101, 'I built a hiring portal with Django REST Framework.', expect.any(Number)))
    await waitFor(() => expect(api.finishAI).toHaveBeenCalledWith('41'))
    expect(rec.stopAndUpload).toHaveBeenCalledWith('41')
    expect(await screen.findByRole('heading', { name: 'Interview complete' })).toBeInTheDocument()
  }, 20000)

  it('shows the joining-window message from the server', async () => {
    api.getAIState.mockResolvedValue(LOBBY)
    api.startAI.mockRejectedValue({ code: 'too_early', message: 'You can join 10 minutes before the start time.' })
    at('/portal/ai-interview/41', '/portal/ai-interview/:id', <AIInterviewPage />)
    fireEvent.click(await screen.findByRole('button', { name: /Turn on camera/ }))
    const start = screen.getByRole('button', { name: /Start interview/ })
    await waitFor(() => expect(start).toBeEnabled())
    fireEvent.click(start)
    expect(await screen.findByRole('alert')).toHaveTextContent('You can join 10 minutes before the start time.')
    expect(api.startAI).toHaveBeenCalledWith('41', false)
  })

  it('asks before ending early', async () => {
    api.getAIState.mockResolvedValue(LIVE)
    api.finishAI.mockResolvedValue({ ...LIVE, status: 'completed', question: null })
    at('/portal/ai-interview/41', '/portal/ai-interview/:id', <AIInterviewPage />)
    fireEvent.click(await screen.findByRole('button', { name: 'End interview' }))
    const d = screen.getByRole('dialog')
    expect(d).toHaveTextContent('You answered 0 of 8 questions.')
    fireEvent.click(within(d).getByRole('button', { name: 'End interview' }))
    await waitFor(() => expect(api.finishAI).toHaveBeenCalledWith('41'))
  })
})
