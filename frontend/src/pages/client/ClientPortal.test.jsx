import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { vi } from 'vitest'
import * as api from '../../api/hiring.js'
import App from '../../App.jsx'
import renderWithAuth, { USERS, page } from '../../test/renderWithAuth.jsx'
import ClientCandidatesPage from './ClientCandidatesPage.jsx'
import ClientHomePage from './ClientHomePage.jsx'
import ClientJobRequestsPage from './ClientJobRequestsPage.jsx'
import ClientOffersPage from './ClientOffersPage.jsx'

vi.mock('../../api/hiring.js', () => ({
  clientJobs: vi.fn(), clientDecideJob: vi.fn(), clientCandidates: vi.fn(), clientDecideCandidate: vi.fn(),
  clientOffers: vi.fn(), clientJobRequests: vi.fn(), createJobRequest: vi.fn(),
}))
vi.mock('../../api/platform.js', () => ({
  listNotifications: vi.fn(async () => ({ count: 0, next: null, previous: null, results: [] })),
}))

const a = ['assigned']
const CLIENT = {
  ...USERS.client,
  permissions: { 'jobs.read': a, 'jobs.approve': a, 'candidates.read': a, 'interviews.read': a, 'interviews.feedback': a, 'offers.read': a },
}
const SHARED = {
  share_id: 12, application: 501, job: 22, job_title: 'Python Developer', status: 'round2_passed', shared_at: '2026-11-30T10:00:00Z', note: 'Strong backend profile',
  candidate: { id: 180, name: 'Candidate #180', current_title: 'Python Developer', total_exp_months: 50, skills: ['Python', 'Django'], highest_qualification: 'B.E.' },
  screening: { score: 73, reason: 'Matches 5 of 6 required skills.', matched_skills: ['Python'], missing_skills: ['Celery'] },
  rounds: { screening_score: 73, round2_percent: 100 }, feedback: [],
}

beforeEach(() => vi.clearAllMocks())

describe('ClientHomePage', () => {
  it('lists my jobs and approves one waiting for approval', async () => {
    api.clientJobs.mockResolvedValue(page([{ id: 30, title: 'Data Engineer (fictional)', status: 'pending_approval', openings: 2, application_count: 0 }]))
    api.clientDecideJob.mockResolvedValue({})
    renderWithAuth(<ClientHomePage />, { user: CLIENT })
    fireEvent.click(await screen.findByRole('button', { name: /Approve/ }))
    await waitFor(() => expect(api.clientDecideJob).toHaveBeenCalledWith(30, true, ''))
  })

  it('sends a job back only with a comment', async () => {
    api.clientJobs.mockResolvedValue(page([{ id: 30, title: 'Data Engineer (fictional)', status: 'pending_approval', openings: 2, application_count: 0 }]))
    api.clientDecideJob.mockResolvedValue({})
    renderWithAuth(<ClientHomePage />, { user: CLIENT })
    fireEvent.click(await screen.findByRole('button', { name: 'Send back' }))
    const d = screen.getByRole('dialog')
    fireEvent.change(within(d).getByLabelText('Reason (required)'), { target: { value: 'Budget is per month, not per year' } })
    fireEvent.click(within(d).getByRole('button', { name: 'Send back' }))
    await waitFor(() => expect(api.clientDecideJob).toHaveBeenCalledWith(30, false, 'Budget is per month, not per year'))
  })
})

describe('ClientCandidatesPage', () => {
  it('shows a shared (blind) candidate with scores and needs a comment to reject', async () => {
    api.clientCandidates.mockResolvedValue(page([SHARED]))
    api.clientDecideCandidate.mockResolvedValue({})
    renderWithAuth(<ClientCandidatesPage />, { user: CLIENT })
    expect(await screen.findByText('Candidate #180')).toBeInTheDocument()
    expect(screen.getByText('Match 73%')).toBeInTheDocument()
    expect(screen.getByText(/Agency note: Strong backend profile/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Give feedback' }))
    const d = screen.getByRole('dialog')
    fireEvent.change(within(d).getByLabelText('Your decision'), { target: { value: 'rejected' } })
    expect(within(d).getByRole('button', { name: 'Save' })).toBeDisabled()
    fireEvent.change(within(d).getByLabelText('Comment (required)'), { target: { value: 'We need Celery in production' } })
    fireEvent.click(within(d).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.clientDecideCandidate).toHaveBeenCalledWith(12, 'rejected', 'We need Celery in production'))
  })

  it('shows an empty state', async () => {
    api.clientCandidates.mockResolvedValue(page([]))
    renderWithAuth(<ClientCandidatesPage />, { user: CLIENT })
    expect(await screen.findByText('No candidates shared yet')).toBeInTheDocument()
  })
})

describe('ClientJobRequestsPage', () => {
  it('sends a new job request', async () => {
    api.clientJobRequests.mockResolvedValue(page([]))
    api.createJobRequest.mockResolvedValue({})
    renderWithAuth(<ClientJobRequestsPage />, { user: CLIENT })
    fireEvent.change(await screen.findByLabelText('Job title'), { target: { value: 'Data Engineer' } })
    fireEvent.change(screen.getByLabelText('What the person will do'), { target: { value: 'Build pipelines.' } })
    fireEvent.change(screen.getByLabelText('Budget to (₹/yr)'), { target: { value: '1800000' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send request' }))
    await waitFor(() => expect(api.createJobRequest).toHaveBeenCalledWith({ title: 'Data Engineer', description: 'Build pipelines.', skills: [], openings: 1, budget_min: null, budget_max: 1800000 }))
  })
})

describe('ClientOffersPage', () => {
  it('lists offers without salary', async () => {
    api.clientOffers.mockResolvedValue(page([{ id: 61, candidate_name: 'Priya (fictional)', job_title: 'Python Developer', designation: 'Python Developer', joining_date: '2027-01-04', status: 'accepted', sent_at: '2026-11-30T10:00:00Z', accepted_at: '2026-12-01T10:00:00Z' }]))
    renderWithAuth(<ClientOffersPage />, { user: CLIENT })
    expect((await screen.findAllByText('Priya (fictional)')).length).toBeGreaterThan(0)
    expect(screen.queryByText(/₹/)).not.toBeInTheDocument()
  })
})

describe('client portal guards (full app)', () => {
  it('opens the client dashboard for a client', async () => {
    api.clientJobs.mockResolvedValue(page([]))
    renderWithAuth(<App />, { user: CLIENT, route: '/client' })
    expect(await screen.findByText(/Hello, Cara Client/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Shared candidates/ })).toHaveAttribute('href', '/client/candidates')
  })

  it('sends a candidate away from the client portal', async () => {
    renderWithAuth(<App />, { user: USERS.candidate, route: '/client/candidates' })
    expect(await screen.findByText(/Hello, Kavya Candidate/)).toBeInTheDocument()
  })
})
