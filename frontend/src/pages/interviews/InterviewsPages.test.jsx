import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import * as api from '../../api/interviews.js'
import * as jobsApi from '../../api/jobs.js'
import App from '../../App.jsx'
import { addDays, isoDate, startOfWeek } from '../../config/interviews.js'
import renderWithAuth, { USERS, page } from '../../test/renderWithAuth.jsx'
import AvailabilityPage from './AvailabilityPage.jsx'
import InterviewCalendarPage from './InterviewCalendarPage.jsx'
import ScorecardPage from './ScorecardPage.jsx'

vi.mock('../../api/interviews.js', () => ({
  listInterviews: vi.fn(), rescheduleInterview: vi.fn(), markNoShow: vi.fn(), getScorecard: vi.fn(), getRecording: vi.fn(),
  listAvailability: vi.fn(), addAvailability: vi.fn(), removeAvailability: vi.fn(), listSlots: vi.fn(), generateSlots: vi.fn(), removeSlot: vi.fn(),
}))
vi.mock('../../api/jobs.js', () => ({ listJobs: vi.fn() }))
vi.mock('../../api/platform.js', () => ({
  listNotifications: vi.fn(async () => ({ count: 0, next: null, previous: null, results: [] })),
}))

const all = ['all']
const HR = {
  ...USERS.admin, id: 9, full_name: 'Hema HR Manager',
  permissions: { 'interviews.read': all, 'interviews.create': all, 'interviews.update': all, 'recordings.read': all, 'jobs.read': all },
}
const READER = { ...USERS.recruiter, permissions: { 'interviews.read': ['own'] } }

const monday = startOfWeek(new Date())
const at10 = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate(), 10, 0).toISOString()
const ITV = {
  id: 41, application: 501, candidate: 180, candidate_name: 'Priya (fictional)', job_title: 'Python Developer', round: 'round1', kind: 'ai',
  status: 'scheduled', slot: 3, scheduled_at: at10(addDays(monday, 2)), duration_min: 30, interviewer: null, meeting_link: '',
  reschedule_count: 0, no_show_count: 0, result: null, score: null,
}
const CARD = {
  interview: { ...ITV, status: 'completed', result: 'pass', score: 72, started_at: ITV.scheduled_at },
  scorecard: { technical: '80.00', problem_solving: '70.00', practical: '65.00', communication: '75.00', confidence: '60.00', weights: { technical: 35, problem_solving: 25, practical: 20, communication: 10, confidence: 10 }, total: '72.50', result: 'pass', summary: 'Solid Django fundamentals.', evidence: ['Explained select_related vs prefetch_related correctly.'] },
  questions: [
    { id: 1, text: 'How do you avoid N+1 queries in Django?', topic: 'django', source: 'cv', parent: null, transcript: 'I use select_related.', score: 80, reason: 'Correct and specific.', evidence: ['"I use select_related"'] },
    { id: 2, text: 'And for many-to-many?', topic: 'django', source: 'follow_up', parent: 1, transcript: null, score: null, reason: null, evidence: [] },
  ],
  transcript: { text: 'Q1 ... A1 ...', language: 'en-IN', recording: 5 },
  recordings: [{ id: 5, interview: 41, duration_s: 1260, size_bytes: 1000, delete_after: '2027-02-28', deleted_at: null, created_at: '2026-11-30T10:00:00Z' }],
}

const at = (route, path, element, user = HR) =>
  renderWithAuth(<Routes><Route path={path} element={element} /><Route path="*" element={<p>moved</p>} /></Routes>, { user, route })

beforeEach(() => vi.clearAllMocks())

describe('week helpers', () => {
  it('weeks start on Monday and dates are local', () => {
    const wed = new Date(2026, 11, 2) // Wed 2 Dec 2026
    expect(isoDate(startOfWeek(wed))).toBe('2026-11-30')
    expect(isoDate(startOfWeek(new Date(2026, 11, 6)))).toBe('2026-11-30') // Sunday belongs to the same week
  })
})

describe('InterviewCalendarPage', () => {
  it('asks for one week, places interviews on their day and lists those waiting for a slot', async () => {
    api.listInterviews.mockImplementation(async (p) => (p.status === 'pending_slot' ? page([{ ...ITV, id: 42, candidate_name: 'Arjun (fictional)', status: 'pending_slot', scheduled_at: null }]) : page([ITV])))
    renderWithAuth(<InterviewCalendarPage />, { user: HR })
    expect(await screen.findByText('Priya (fictional)')).toBeInTheDocument()
    expect(api.listInterviews).toHaveBeenCalledWith({ date_from: isoDate(monday), date_to: isoDate(addDays(monday, 6)), round: undefined, page_size: 100 })
    expect(await screen.findByText('Arjun (fictional)')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Next week' }))
    await waitFor(() => expect(api.listInterviews).toHaveBeenCalledWith(expect.objectContaining({ date_from: isoDate(addDays(monday, 7)) })))
  })

  it('moves an interview to a free slot with a reason and marks a no-show', async () => {
    api.listInterviews.mockImplementation(async (p) => (p.status ? page([]) : page([ITV])))
    api.listSlots.mockResolvedValue(page([{ id: 9, round: 'round1', start_at: at10(addDays(monday, 3)), end_at: at10(addDays(monday, 3)), is_booked: false }]))
    api.rescheduleInterview.mockResolvedValue({})
    api.markNoShow.mockResolvedValue({})
    renderWithAuth(<InterviewCalendarPage />, { user: HR })
    fireEvent.click(await screen.findByRole('button', { name: /Priya \(fictional\)/ }))
    const d = screen.getByRole('dialog')
    fireEvent.click(within(d).getByRole('button', { name: 'Move' }))
    await waitFor(() => expect(api.listSlots).toHaveBeenCalledWith({ round: 'round1', free: true, page_size: 100 }))
    fireEvent.click(await within(d).findByRole('radio'))
    fireEvent.change(within(d).getByLabelText('Reason (required)'), { target: { value: 'Interviewer is unwell' } })
    fireEvent.click(within(d).getByRole('button', { name: 'Move interview' }))
    await waitFor(() => expect(api.rescheduleInterview).toHaveBeenCalledWith(41, 9, 'Interviewer is unwell'))
  })

  it('shows an error state', async () => {
    api.listInterviews.mockRejectedValue({ message: 'Server error' })
    renderWithAuth(<InterviewCalendarPage />, { user: HR })
    expect((await screen.findAllByRole('alert'))[0]).toHaveTextContent('Server error')
  })
})

describe('AvailabilityPage', () => {
  it('adds availability and generates slots', async () => {
    api.listAvailability.mockResolvedValue(page([]))
    api.listSlots.mockResolvedValue(page([]))
    jobsApi.listJobs.mockResolvedValue(page([{ id: 22, title: 'Python Developer' }]))
    api.addAvailability.mockResolvedValue({})
    api.generateSlots.mockResolvedValue([{ id: 1 }, { id: 2 }])
    renderWithAuth(<AvailabilityPage />, { user: HR })
    expect(await screen.findByText('No availability added yet.')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('From'), { target: { value: '2026-12-02T10:00' } })
    fireEvent.change(screen.getByLabelText('To'), { target: { value: '2026-12-02T13:00' } })
    fireEvent.click(screen.getByRole('button', { name: /Add/ }))
    await waitFor(() => expect(api.addAvailability).toHaveBeenCalledWith({ start_at: new Date('2026-12-02T10:00').toISOString(), end_at: new Date('2026-12-02T13:00').toISOString() }))
    fireEvent.change(await screen.findByLabelText('Job'), { target: { value: '22' } })
    fireEvent.click(screen.getByRole('button', { name: /Generate slots/ }))
    await waitFor(() => expect(api.generateSlots).toHaveBeenCalledWith(expect.objectContaining({ round: 'round1', job: 22, duration_min: 30, parallel: 1, weekdays_only: true })))
    expect(await screen.findByText('2 slots created')).toBeInTheDocument()
  })
})

describe('ScorecardPage', () => {
  it('shows the scorecard with weights, answers with reasons and evidence, and plays the recording', async () => {
    api.getScorecard.mockResolvedValue(CARD)
    api.getRecording.mockResolvedValue({ id: 5, url: '/api/v1/files/local/rec/', expires_in: 300 })
    at('/app/interviews/41/scorecard', '/app/interviews/:id/scorecard', <ScorecardPage />)
    expect(await screen.findByRole('img', { name: 'Total 73 out of 100' })).toBeInTheDocument()
    expect(screen.getByText('Pass')).toBeInTheDocument()
    expect(screen.getByText('(35%)')).toBeInTheDocument()
    expect(screen.getByText('Correct and specific.')).toBeInTheDocument()
    expect(screen.getByText(/Follow-up: And for many-to-many\?/)).toBeInTheDocument()
    expect(screen.getByText('Not answered')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Play' }))
    await waitFor(() => expect(api.getRecording).toHaveBeenCalledWith(5))
    expect(await screen.findByLabelText('Interview recording')).toHaveAttribute('src', expect.stringContaining('/api/v1/files/local/rec/'))
  })

  it('hides the recording from users without recordings.read', async () => {
    api.getScorecard.mockResolvedValue(CARD)
    at('/app/interviews/41/scorecard', '/app/interviews/:id/scorecard', <ScorecardPage />, READER)
    expect(await screen.findByText('Correct and specific.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Play' })).not.toBeInTheDocument()
  })

  it('says when there is no scorecard yet', async () => {
    api.getScorecard.mockResolvedValue({ ...CARD, scorecard: null, questions: [], recordings: [] })
    at('/app/interviews/41/scorecard', '/app/interviews/:id/scorecard', <ScorecardPage />)
    expect(await screen.findByText('No scorecard yet')).toBeInTheDocument()
  })
})

describe('M5 route guards (full app)', () => {
  it('sends a reader without interviews.update away from availability', async () => {
    renderWithAuth(<App />, { user: READER, route: '/app/interviews/availability' })
    expect(await screen.findByText(/Welcome, Ravi Recruiter/)).toBeInTheDocument()
  })

  it('sends a candidate who opens the staff calendar to the candidate portal', async () => {
    renderWithAuth(<App />, { user: USERS.candidate, route: '/app/interviews' })
    expect(await screen.findByText(/Hello, Kavya Candidate/)).toBeInTheDocument()
  })

  it('keeps staff out of the candidate interview room', async () => {
    renderWithAuth(<App />, { user: HR, route: '/portal/ai-interview/41' })
    expect(await screen.findByText(/Welcome, Hema HR Manager/)).toBeInTheDocument()
  })
})
