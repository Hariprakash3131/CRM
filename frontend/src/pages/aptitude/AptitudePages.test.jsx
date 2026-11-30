import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import * as api from '../../api/aptitude.js'
import * as jobsApi from '../../api/jobs.js'
import App from '../../App.jsx'
import renderWithAuth, { USERS, page } from '../../test/renderWithAuth.jsx'
import AttemptListPage from './AttemptListPage.jsx'
import AttemptReportPage from './AttemptReportPage.jsx'
import QuestionBankPage from './QuestionBankPage.jsx'
import TestBuilderPage from './TestBuilderPage.jsx'
import TestListPage from './TestListPage.jsx'

vi.mock('../../api/aptitude.js', () => ({
  listQuestions: vi.fn(), createQuestion: vi.fn(), updateQuestion: vi.fn(), deleteQuestion: vi.fn(), importQuestions: vi.fn(),
  listTests: vi.fn(), getTest: vi.fn(), createTest: vi.fn(), updateTest: vi.fn(), inviteToTest: vi.fn(),
  listAttempts: vi.fn(), getAttemptReport: vi.fn(), reviewAttempt: vi.fn(), getEvidenceUrl: vi.fn(), listReviewQueue: vi.fn(),
}))
vi.mock('../../api/jobs.js', () => ({ listJobs: vi.fn(), listApplications: vi.fn() }))
vi.mock('../../api/platform.js', () => ({
  listNotifications: vi.fn(async () => ({ count: 0, next: null, previous: null, results: [] })),
}))

const all = ['all']
const HR = {
  ...USERS.admin, id: 9, full_name: 'Hema HR Manager',
  permissions: {
    'aptitude.read': all, 'aptitude.create': all, 'aptitude.update': all, 'aptitude.delete': all,
    'proctoring.read': all, 'proctoring.review': all, 'jobs.read': all,
  },
}
const VIEWER = { ...USERS.recruiter, permissions: { 'aptitude.read': ['all'] } }

const Q = { id: 330, topic: 'quantitative', difficulty: 'hard', kind: 'mcq_single', text: 'Train distance? (fictional)', options: ['415', '423'], answer: [1], marks: 1, explanation: '', is_active: true }
const TEST = { id: 11, name: 'General Aptitude (fictional)', job: null, duration_min: 30, counts_by_difficulty: { easy: 4, medium: 4, hard: 2 }, topics: ['quantitative'], pass_percent: 50, validity_hours: 72, is_active: true, question_count: 10 }
const REPORT = {
  attempt_id: 121, test: 'General Aptitude (fictional)', candidate_id: 193, application_id: 193, status: 'frozen',
  score: 0, max_score: 10, percent: 0, pass_percent: 50, passed: null, integrity_score: 50, strikes: 3,
  review_status: 'pending', review_reason: '', counts: { correct: 0, wrong: 1, skipped: 9 },
  questions: [{ order: 1, question_id: 330, topic: 'quantitative', difficulty: 'hard', text: 'Train distance? (fictional)', result: 'wrong', given: 0, correct_answer: [1], marks: 0, time_ms: 12000 }],
  violations: [
    { id: 7, kind: 'multiple_faces', label: 'More than one face', points: 20, strike_no: 1, occurred_at: '2026-11-29T13:38:34Z', has_clip: true, has_screenshot: true },
    { id: 8, kind: 'tab_switch', label: 'Tab or window switch', points: 10, strike_no: 2, occurred_at: '2026-11-29T13:38:35Z', has_clip: false, has_screenshot: false },
  ],
}

const at = (route, path, element, user = HR) =>
  renderWithAuth(<Routes><Route path={path} element={element} /><Route path="*" element={<p>moved</p>} /></Routes>, { user, route })

beforeEach(() => vi.clearAllMocks())

describe('QuestionBankPage', () => {
  it('lists, filters and adds a question with its correct option', async () => {
    api.listQuestions.mockResolvedValue(page([Q]))
    api.createQuestion.mockResolvedValue({})
    renderWithAuth(<QuestionBankPage />, { user: HR })
    expect((await screen.findAllByText('Train distance? (fictional)')).length).toBeGreaterThan(0)
    fireEvent.change(screen.getByLabelText('Difficulty'), { target: { value: 'hard' } })
    await waitFor(() => expect(api.listQuestions).toHaveBeenLastCalledWith(expect.objectContaining({ difficulty: 'hard', page: 1 })))
    fireEvent.click(screen.getByRole('button', { name: /New question/ }))
    const d = screen.getByRole('dialog')
    fireEvent.change(within(d).getByLabelText('Topic'), { target: { value: 'logical' } })
    fireEvent.change(within(d).getByLabelText('Question'), { target: { value: 'Next in 2, 4, 8?' } })
    fireEvent.change(within(d).getByLabelText('Option A'), { target: { value: '12' } })
    fireEvent.change(within(d).getByLabelText('Option B'), { target: { value: '16' } })
    fireEvent.click(within(d).getByLabelText('Option B is correct'))
    fireEvent.click(within(d).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.createQuestion).toHaveBeenCalledWith(expect.objectContaining({
      topic: 'logical', kind: 'mcq_single', options: ['12', '16'], answer: [1], marks: 1,
    })))
  })

  it('imports a CSV and lists bad rows', async () => {
    api.listQuestions.mockResolvedValue(page([]))
    api.importQuestions.mockResolvedValue({ created: 0, errors: [{ row: 3, error: 'Unknown difficulty' }] })
    renderWithAuth(<QuestionBankPage />, { user: HR })
    expect(await screen.findByText('No questions found')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Import CSV/ }))
    fireEvent.change(screen.getByLabelText('CSV file'), { target: { files: [new File(['topic'], 'q.csv', { type: 'text/csv' })] } })
    fireEvent.click(screen.getByRole('button', { name: 'Import' }))
    expect(await screen.findByText(/Row 3: Unknown difficulty/)).toBeInTheDocument()
  })

  it('hides write buttons from a read-only user and shows errors', async () => {
    api.listQuestions.mockRejectedValue({ message: 'Server error' })
    renderWithAuth(<QuestionBankPage />, { user: VIEWER })
    expect(await screen.findByRole('alert')).toHaveTextContent('Server error')
    expect(screen.queryByRole('button', { name: /New question|Import CSV/ })).not.toBeInTheDocument()
  })
})

describe('TestListPage + TestBuilderPage', () => {
  it('lists tests', async () => {
    api.listTests.mockResolvedValue(page([TEST]))
    renderWithAuth(<TestListPage />, { user: HR })
    expect((await screen.findAllByText('General Aptitude (fictional)')).length).toBeGreaterThan(0)
  })

  it('creates a test with counts per difficulty', async () => {
    jobsApi.listJobs.mockResolvedValue(page([{ id: 22, title: 'Python Developer' }]))
    api.createTest.mockResolvedValue({ id: 12 })
    at('/app/aptitude/tests/new', '/app/aptitude/tests/new', <TestBuilderPage />)
    fireEvent.change(screen.getByLabelText('Test name'), { target: { value: 'Python screen' } })
    fireEvent.change(await screen.findByLabelText('Job (optional)'), { target: { value: '22' } })
    fireEvent.change(screen.getByLabelText('Hard'), { target: { value: '3' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create test' }))
    await waitFor(() => expect(api.createTest).toHaveBeenCalledWith(expect.objectContaining({
      name: 'Python screen', job: 22, counts_by_difficulty: { easy: 4, medium: 4, hard: 3 }, pass_percent: 50,
    })))
  })

  it('invites shortlisted candidates and shows per-candidate results', async () => {
    api.getTest.mockResolvedValue(TEST)
    jobsApi.listJobs.mockResolvedValue(page([{ id: 22, title: 'Python Developer' }]))
    jobsApi.listApplications.mockResolvedValue(page([{ id: 501, candidate_name: 'Priya (fictional)' }, { id: 502, candidate_name: 'Arjun (fictional)' }]))
    api.inviteToTest.mockResolvedValue([
      { application: 501, invite: 9, expires_at: '2026-12-03T10:00:00Z', error: null },
      { application: 502, invite: null, expires_at: null, error: 'Already invited.' },
    ])
    at('/app/aptitude/tests/11', '/app/aptitude/tests/:id', <TestBuilderPage />)
    expect(await screen.findByDisplayValue('General Aptitude (fictional)')).toBeInTheDocument()
    fireEvent.change(await screen.findByLabelText('Job'), { target: { value: '22' } })
    await waitFor(() => expect(jobsApi.listApplications).toHaveBeenCalledWith({ job: '22', status: 'shortlisted', page_size: 100 }))
    fireEvent.click(await screen.findByLabelText('Priya (fictional)'))
    fireEvent.click(screen.getByLabelText('Arjun (fictional)'))
    fireEvent.click(screen.getByRole('button', { name: /Send test links \(2\)/ }))
    await waitFor(() => expect(api.inviteToTest).toHaveBeenCalledWith(11, [501, 502]))
    expect(await screen.findByText(/Arjun \(fictional\): Already invited./)).toBeInTheDocument()
  })
})

describe('AttemptReportPage', () => {
  it('shows score, integrity, the violation timeline and opens a clip', async () => {
    api.getAttemptReport.mockResolvedValue(REPORT)
    api.getEvidenceUrl.mockResolvedValue('http://localhost:8000/api/v1/files/local/abc/')
    at('/app/aptitude/attempts/121', '/app/aptitude/attempts/:id', <AttemptReportPage />)
    expect(await screen.findByText('50 / 100')).toBeInTheDocument()
    expect(screen.getByText('3 of 3')).toBeInTheDocument()
    expect(screen.getByText('More than one face')).toBeInTheDocument()
    expect(screen.getByText(/waits for a recruiter review/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Clip' }))
    await waitFor(() => expect(api.getEvidenceUrl).toHaveBeenCalledWith('121', 7, 'clip'))
    expect(await screen.findByLabelText('Violation clip')).toHaveAttribute('src', 'http://localhost:8000/api/v1/files/local/abc/')
  })

  it('reviews a frozen test only with a reason and can let it resume', async () => {
    api.getAttemptReport.mockResolvedValue(REPORT)
    api.reviewAttempt.mockResolvedValue({})
    at('/app/aptitude/attempts/121', '/app/aptitude/attempts/:id', <AttemptReportPage />)
    fireEvent.click(await screen.findByRole('button', { name: 'Review' }))
    const d = screen.getByRole('dialog')
    expect(within(d).getByRole('button', { name: 'Save review' })).toBeDisabled()
    fireEvent.click(within(d).getByLabelText(/continue the test/))
    fireEvent.change(within(d).getByLabelText('Reason (required)'), { target: { value: 'Second face was a family member passing by' } })
    fireEvent.click(within(d).getByRole('button', { name: 'Save review' }))
    await waitFor(() => expect(api.reviewAttempt).toHaveBeenCalledWith('121', 'valid', 'Second face was a family member passing by', true))
  })

  it('shows an error state', async () => {
    api.getAttemptReport.mockRejectedValue({ message: 'Not found.' })
    at('/app/aptitude/attempts/9', '/app/aptitude/attempts/:id', <AttemptReportPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Not found.')
  })
})

describe('AttemptListPage', () => {
  it('lists attempts with a review filter', async () => {
    api.listAttempts.mockResolvedValue(page([{ id: 121, candidate_name: 'Ajay (fictional)', test: 'General', status: 'frozen', percent: 0, integrity_score: 50, strikes: 3, review_status: 'pending', submitted_at: null }]))
    renderWithAuth(<AttemptListPage />, { user: HR })
    expect((await screen.findAllByText('Ajay (fictional)')).length).toBeGreaterThan(0)
    fireEvent.change(screen.getByLabelText('Review status'), { target: { value: 'pending' } })
    await waitFor(() => expect(api.listAttempts).toHaveBeenLastCalledWith({ page: 1, review_status: 'pending' }))
  })

  it('review queue uses the queue endpoint and shows an empty state', async () => {
    api.listReviewQueue.mockResolvedValue(page([]))
    renderWithAuth(<AttemptListPage queue />, { user: HR })
    expect(await screen.findByText('Nothing to review')).toBeInTheDocument()
    expect(api.listAttempts).not.toHaveBeenCalled()
  })
})

describe('M4 route guards (full app)', () => {
  it('sends a user without proctoring.review away from the review queue', async () => {
    renderWithAuth(<App />, { user: VIEWER, route: '/app/proctoring/review' })
    expect(await screen.findByText(/Welcome, Ravi Recruiter/)).toBeInTheDocument()
  })

  it('sends a candidate who opens the question bank to the candidate portal', async () => {
    renderWithAuth(<App />, { user: USERS.candidate, route: '/app/aptitude/questions' })
    expect(await screen.findByText(/Hello, Kavya Candidate/)).toBeInTheDocument()
  })
})
