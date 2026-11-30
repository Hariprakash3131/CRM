import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import * as api from '../../api/candidates.js'
import * as jobsApi from '../../api/jobs.js'
import App from '../../App.jsx'
import renderWithAuth, { USERS, page } from '../../test/renderWithAuth.jsx'
import CandidateListPage from './CandidateListPage.jsx'
import CandidateProfilePage from './CandidateProfilePage.jsx'
import ComparePage from './ComparePage.jsx'
import CvFlagsPage from './CvFlagsPage.jsx'
import ShortlistBoardPage from './ShortlistBoardPage.jsx'
import TalentPoolPage from './TalentPoolPage.jsx'

vi.mock('../../api/candidates.js', () => ({
  listCandidates: vi.fn(), getCandidate: vi.fn(), getTimeline: vi.fn(), getScreening: vi.fn(),
  rescreen: vi.fn(), changeStatus: vi.fn(), compareCandidates: vi.fn(), overrideScreening: vi.fn(),
  listCvFlags: vi.fn(), reviewCvFlag: vi.fn(), listTalentPool: vi.fn(), addToTalentPool: vi.fn(),
  removeFromTalentPool: vi.fn(),
}))
vi.mock('../../api/jobs.js', () => ({ getJob: vi.fn(), listApplications: vi.fn() }))
vi.mock('../../api/platform.js', () => ({
  listNotifications: vi.fn(async () => ({ count: 0, next: null, previous: null, results: [] })),
}))

const all = ['all']
const HR = {
  ...USERS.admin, id: 9, full_name: 'Hema HR Manager', roles: ['HR Manager'],
  permissions: {
    'candidates.read': all, 'candidates.create': all, 'candidates.update': all, 'candidates.delete': all,
    'screening.read': all, 'screening.override': all, 'jobs.read': all,
  },
}
const READER = { ...USERS.recruiter, permissions: { 'candidates.read': ['own'], 'screening.read': ['own'] } }

const ROW = {
  id: 180, full_name: 'Priya Kumar (fictional)', email: 'priya@candidates.example.test', phone: '+919000000010',
  location: 'Pune', current_title: 'Python Developer', total_exp_months: 50, highest_qualification: 'B.E.',
  skills: ['Python', 'Django'], source_code: 'career-page', blind: false, created_at: '2026-11-29T10:00:00Z',
}
const RESULT = {
  id: 77, application: 501, job: 22, job_title: 'Python Developer', candidate: 180, score: 73,
  breakdown: { skills: 29.2, experience: 18.25, projects: 10.95, qualification: 7.3, other: 7.3 },
  weights: { skills: 40, experience: 25, projects: 15, qualification: 10, other: 10 },
  matched_skills: ['Python', 'Django'], missing_skills: ['Celery'], experience_gap_months: 0,
  reason: 'Matches 5 of 6 required skills; missing Celery.',
  evidence: ['Suncoast Labs (fictional) - Python Developer (Oct 2022 - Present)'],
  decision: 'shortlisted', final_decision: 'shortlisted', model: 'seed-fake', prompt_version: 'seed-v1',
}
const DETAIL = {
  ...ROW, skill_rows: [{ id: 1, name: 'Python', years: '5.0' }], experience: [], education: [], projects: [],
  files: [{ id: 1, original_name: 'priya-cv.pdf', parse_status: 'parsed' }], in_talent_pool: false,
  current_ctc: 770000, expected_ctc: 900000, notice_days: 15, availability: 'Weekdays',
  applications: [{ id: 501, job: 22, job_title: 'Python Developer', status: 'shortlisted', applied_at: '2026-11-04T10:00:00Z', duplicate_match: '', score: 73 }],
}

const at = (route, path, element, user = HR) =>
  renderWithAuth(<Routes><Route path={path} element={element} /><Route path="*" element={<p>moved</p>} /></Routes>, { user, route })

beforeEach(() => {
  vi.clearAllMocks()
  api.getTimeline.mockResolvedValue(page([{ id: 1, kind: 'status_changed', title: 'Shortlisted', payload: {}, actor_name: 'Ravi', created_at: '2026-11-05T10:00:00Z' }]))
})

describe('CandidateListPage', () => {
  it('lists candidates, filters, and picks two to compare', async () => {
    api.listCandidates.mockResolvedValue(page([ROW, { ...ROW, id: 181, full_name: 'Candidate #181', blind: true }]))
    at('/app/candidates', '/app/candidates', <CandidateListPage />)
    expect((await screen.findAllByText('Priya Kumar (fictional)')).length).toBeGreaterThan(0)
    expect(screen.getAllByLabelText('Identity hidden').length).toBeGreaterThan(0)
    fireEvent.change(screen.getByLabelText('Application status'), { target: { value: 'shortlisted' } })
    await waitFor(() => expect(api.listCandidates).toHaveBeenLastCalledWith(expect.objectContaining({ status: 'shortlisted', page: 1 })))
    const compare = await screen.findByRole('button', { name: /Compare/ })
    expect(compare).toBeDisabled()
    fireEvent.click(screen.getAllByLabelText('Compare Priya Kumar (fictional)')[0])
    fireEvent.click(screen.getAllByLabelText('Compare Candidate #181')[0])
    fireEvent.click(screen.getByRole('button', { name: /Compare \(2\)/ }))
    expect(await screen.findByText('moved')).toBeInTheDocument()
  })

  it('shows empty and error states', async () => {
    api.listCandidates.mockResolvedValueOnce(page([]))
    const { unmount } = at('/app/candidates', '/app/candidates', <CandidateListPage />)
    expect(await screen.findByText('No candidates match')).toBeInTheDocument()
    unmount()
    api.listCandidates.mockRejectedValueOnce({ message: 'Server error' })
    at('/app/candidates', '/app/candidates', <CandidateListPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Server error')
  })
})

describe('CandidateProfilePage', () => {
  it('shows the AI match card with reason and evidence, and overrides with a reason', async () => {
    api.getCandidate.mockResolvedValue(DETAIL)
    api.getScreening.mockResolvedValue(page([RESULT]))
    api.overrideScreening.mockResolvedValue({})
    at('/app/candidates/180', '/app/candidates/:id', <CandidateProfilePage />)
    expect(await screen.findByRole('heading', { name: /Priya Kumar/ })).toBeInTheDocument()
    expect(await screen.findByRole('img', { name: 'Match 73 out of 100' })).toBeInTheDocument()
    expect(screen.getByText('Matches 5 of 6 required skills; missing Celery.')).toBeInTheDocument()
    expect(screen.getByText(/Suncoast Labs/)).toBeInTheDocument()
    expect(await screen.findByText('Shortlisted', { selector: 'p' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Override' }))
    const dialog = screen.getByRole('dialog')
    expect(within(dialog).getByRole('button', { name: 'Save override' })).toBeDisabled()
    fireEvent.change(within(dialog).getByLabelText('New decision'), { target: { value: 'not_qualified' } })
    fireEvent.change(within(dialog).getByLabelText('Reason (required)'), { target: { value: 'No production Celery work' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save override' }))
    await waitFor(() => expect(api.overrideScreening).toHaveBeenCalledWith(77, 'not_qualified', 'No production Celery work'))
  })

  it('changes an application status with a reason and adds to the talent pool', async () => {
    api.getCandidate.mockResolvedValue(DETAIL)
    api.getScreening.mockResolvedValue(page([]))
    api.changeStatus.mockResolvedValue({})
    api.addToTalentPool.mockResolvedValue({})
    at('/app/candidates/180', '/app/candidates/:id', <CandidateProfilePage />)
    expect(await screen.findByText('Not screened yet')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Change status' }))
    let dialog = screen.getByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText('Change to'), { target: { value: 'on_hold' } })
    fireEvent.change(within(dialog).getByLabelText('Reason (required)'), { target: { value: 'Waiting for client budget' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Put on hold' }))
    await waitFor(() => expect(api.changeStatus).toHaveBeenCalledWith(180, 501, 'on_hold', 'Waiting for client budget'))
    fireEvent.click(await screen.findByRole('button', { name: /Add to talent pool/ }))
    dialog = screen.getByRole('dialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add to pool' }))
    await waitFor(() => expect(api.addToTalentPool).toHaveBeenCalledWith(180, [], ''))
  })

  it('hides contact details for a blind candidate and actions for a read-only user', async () => {
    api.getCandidate.mockResolvedValue({ ...DETAIL, full_name: 'Candidate #180', email: null, phone: null, blind: true })
    api.getScreening.mockResolvedValue(page([RESULT]))
    at('/app/candidates/180', '/app/candidates/:id', <CandidateProfilePage />, READER)
    expect(await screen.findByText(/name and contact details stay hidden/)).toBeInTheDocument()
    expect(await screen.findByText('Shortlisted', { selector: 'p' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Override|Change status|Add to talent pool/ })).not.toBeInTheDocument()
  })

  it('shows an error state', async () => {
    api.getCandidate.mockRejectedValue({ message: 'Not found.' })
    api.getScreening.mockResolvedValue(page([]))
    at('/app/candidates/9', '/app/candidates/:id', <CandidateProfilePage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Not found.')
  })
})

describe('TalentPoolPage', () => {
  it('lists entries, filters by tag and removes one', async () => {
    api.listTalentPool.mockResolvedValue(page([{ id: 23, candidate: 192, candidate_name: 'Revathi Nair (fictional)', tags: ['analyst'], note: 'Future', created_at: '2026-11-29T10:00:00Z' }]))
    api.removeFromTalentPool.mockResolvedValue({})
    renderWithAuth(<TalentPoolPage />, { user: HR })
    expect((await screen.findAllByText('Revathi Nair (fictional)')).length).toBeGreaterThan(0)
    fireEvent.change(screen.getByLabelText('Filter by tag'), { target: { value: 'analyst' } })
    await waitFor(() => expect(api.listTalentPool).toHaveBeenLastCalledWith({ page: 1, tag: 'analyst' }))
    fireEvent.click((await screen.findAllByRole('button', { name: 'Remove' }))[0])
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Remove' }))
    await waitFor(() => expect(api.removeFromTalentPool).toHaveBeenCalledWith(23))
  })

  it('shows an empty state', async () => {
    api.listTalentPool.mockResolvedValue(page([]))
    renderWithAuth(<TalentPoolPage />, { user: HR })
    expect(await screen.findByText('The talent pool is empty')).toBeInTheDocument()
  })
})

describe('CvFlagsPage', () => {
  it('confirms an open flag only with a reason', async () => {
    api.listCvFlags.mockResolvedValue(page([{ id: 4, candidate: 180, kind: 'impossible_dates', detail: { note: 'Job ends before it starts' }, status: 'open', created_at: '2026-11-29T10:00:00Z' }]))
    api.reviewCvFlag.mockResolvedValue({})
    renderWithAuth(<CvFlagsPage />, { user: HR })
    expect(api.listCvFlags).toHaveBeenCalledWith({ page: 1, status: 'open' })
    expect(await screen.findByText('Impossible dates')).toBeInTheDocument()
    expect(screen.getByText(/Job ends before it starts/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }))
    const dialog = screen.getByRole('dialog')
    expect(within(dialog).getByRole('button', { name: 'Confirm flag' })).toBeDisabled()
    fireEvent.change(within(dialog).getByLabelText('Reason (required)'), { target: { value: 'Dates checked with the candidate' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Confirm flag' }))
    await waitFor(() => expect(api.reviewCvFlag).toHaveBeenCalledWith(4, 'confirmed', 'Dates checked with the candidate'))
  })

  it('shows an empty state', async () => {
    api.listCvFlags.mockResolvedValue(page([]))
    renderWithAuth(<CvFlagsPage />, { user: HR })
    expect(await screen.findByText('No flags to review')).toBeInTheDocument()
  })
})

describe('ComparePage', () => {
  it('asks for at least two candidates', () => {
    at('/app/candidates/compare?ids=1', '/app/candidates/compare', <ComparePage />)
    expect(screen.getByText('Pick 2 to 4 candidates')).toBeInTheDocument()
    expect(api.compareCandidates).not.toHaveBeenCalled()
  })

  it('shows candidates side by side with score and evidence', async () => {
    api.compareCandidates.mockResolvedValue([
      { candidate: { ...ROW }, screening: RESULT },
      { candidate: { ...ROW, id: 181, full_name: 'Arjun (fictional)' }, screening: null },
    ])
    at('/app/candidates/compare?ids=180,181&job=22', '/app/candidates/compare', <ComparePage />)
    expect(await screen.findByText('Arjun (fictional)')).toBeInTheDocument()
    expect(api.compareCandidates).toHaveBeenCalledWith(['180', '181'], '22')
    expect(screen.getByRole('img', { name: 'Match 73 out of 100' })).toBeInTheDocument()
    expect(screen.getByText('Not screened yet.')).toBeInTheDocument()
  })
})

describe('ShortlistBoardPage', () => {
  const apps = [
    { id: 501, candidate: 180, candidate_name: 'Priya (fictional)', status: 'screened' },
    { id: 502, candidate: 181, candidate_name: 'Arjun (fictional)', status: 'round1_passed' },
  ]
  beforeEach(() => {
    jobsApi.getJob.mockResolvedValue({ id: 22, title: 'Python Developer' })
    jobsApi.listApplications.mockResolvedValue(page(apps))
  })

  it('puts cards in stage columns and rejects through the Move menu with a reason', async () => {
    api.changeStatus.mockResolvedValue({})
    at('/app/jobs/22/board', '/app/jobs/:id/board', <ShortlistBoardPage />)
    const round1 = await screen.findByRole('region', { name: 'Round 1' })
    expect(within(round1).getByText('Arjun (fictional)')).toBeInTheDocument()
    expect(jobsApi.listApplications).toHaveBeenCalledWith({ job: '22', page_size: 100 })
    fireEvent.click(screen.getByRole('button', { name: 'Move Arjun (fictional)' }))
    expect(screen.queryByRole('menuitem', { name: 'Shortlisted' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('menuitem', { name: 'Rejected / closed' }))
    const dialog = screen.getByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText('Reason (required)'), { target: { value: 'Weak system design' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Move' }))
    await waitFor(() => expect(api.changeStatus).toHaveBeenCalledWith(181, 502, 'rejected', 'Weak system design'))
  })

  it('shortlists by drag and drop through an AI override', async () => {
    api.getScreening.mockResolvedValue(page([{ ...RESULT, final_decision: 'recruiter_review' }]))
    api.overrideScreening.mockResolvedValue({})
    at('/app/jobs/22/board', '/app/jobs/:id/board', <ShortlistBoardPage />)
    const card = (await screen.findByText('Priya (fictional)')).closest('li')
    const data = { value: '', setData(_, v) { this.value = v }, getData() { return this.value } }
    fireEvent.dragStart(card, { dataTransfer: data })
    const target = screen.getByRole('region', { name: 'Shortlisted' })
    fireEvent.dragOver(target, { dataTransfer: data })
    fireEvent.drop(target, { dataTransfer: data })
    const dialog = screen.getByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText('Reason (required)'), { target: { value: 'Strong portfolio' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Move' }))
    await waitFor(() => expect(api.overrideScreening).toHaveBeenCalledWith(77, 'shortlisted', 'Strong portfolio'))
    expect(api.getScreening).toHaveBeenCalledWith(180, { job: '22' })
  })
})

describe('M3 route guards (full app)', () => {
  it('sends a recruiter without candidates.read back to /app', async () => {
    renderWithAuth(<App />, { user: USERS.recruiter, route: '/app/candidates' })
    expect(await screen.findByText(/Welcome, Ravi Recruiter/)).toBeInTheDocument()
  })

  it('keeps CV checks for screening.override holders only', async () => {
    renderWithAuth(<App />, { user: READER, route: '/app/cv-flags' })
    expect(await screen.findByText(/Welcome, Ravi Recruiter/)).toBeInTheDocument()
  })

  it('sends a candidate to the candidate portal', async () => {
    renderWithAuth(<App />, { user: USERS.candidate, route: '/app/talent-pool' })
    expect(await screen.findByText(/Hello, Kavya Candidate/)).toBeInTheDocument()
  })
})
