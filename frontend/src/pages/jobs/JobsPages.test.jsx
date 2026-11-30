import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import * as api from '../../api/jobs.js'
import App from '../../App.jsx'
import renderWithAuth, { USERS, authValue, page } from '../../test/renderWithAuth.jsx'
import BulkUploadPage from './BulkUploadPage.jsx'
import JobApprovalsPage from './JobApprovalsPage.jsx'
import JobDetailPage from './JobDetailPage.jsx'
import JobFormPage from './JobFormPage.jsx'
import JobListPage from './JobListPage.jsx'

vi.mock('../../api/jobs.js', () => ({
  listJobs: vi.fn(), getJob: vi.fn(), createJob: vi.fn(), updateJob: vi.fn(), submitJob: vi.fn(),
  approveJob: vi.fn(), rejectJob: vi.fn(), holdJob: vi.fn(), reopenJob: vi.fn(), closeJob: vi.fn(),
  listApplications: vi.fn(), bulkUpload: vi.fn(), getBulkUpload: vi.fn(),
  listPublicJobs: vi.fn(), getPublicJob: vi.fn(), applyToJob: vi.fn(),
}))
vi.mock('../../api/platform.js', () => ({
  listNotifications: vi.fn(async () => ({ count: 0, next: null, previous: null, results: [] })),
}))

const all = ['all']
const HR = {
  ...USERS.admin,
  id: 9,
  full_name: 'Hema HR Manager',
  roles: ['HR Manager'],
  permissions: {
    'jobs.read': all, 'jobs.create': all, 'jobs.update': all, 'jobs.approve': all,
    'candidates.read': all, 'candidates.create': all,
  },
}

const JOB = {
  id: 5, title: 'Backend Developer (fictional)', slug: 'backend-developer', description: 'Build APIs.',
  skills: [{ name: 'Python', required: true }, { name: 'Docker', required: false }],
  min_exp_months: 24, max_exp_months: 60, qualification: 'B.E.', salary_min: 600000, salary_max: 1200000,
  location: 'Pune', work_mode: 'hybrid', openings: 2, status: 'draft', blind_mode: false,
  owner: 9, owner_name: 'Hema HR Manager', rounds: [{ round_type: 'aptitude', order: 1, pass_mark: 50, config: {} }],
  application_count: 0, published_at: null, career_url: null, created_at: '2026-11-30T09:00:00Z',
}

const at = (route, path, element, user = HR) =>
  renderWithAuth(<Routes><Route path={path} element={element} /><Route path="*" element={<p>moved</p>} /></Routes>, { user, route })

beforeEach(() => vi.clearAllMocks())

describe('JobListPage', () => {
  it('lists jobs and filters by status', async () => {
    api.listJobs.mockResolvedValue(page([{ ...JOB, status: 'open', application_count: 3 }]))
    renderWithAuth(<JobListPage />, { user: HR })
    expect((await screen.findAllByText('Backend Developer (fictional)')).length).toBeGreaterThan(0)
    expect(screen.getByRole('button', { name: /New job/ })).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Status'), { target: { value: 'open' } })
    await waitFor(() => expect(api.listJobs).toHaveBeenLastCalledWith({ page: 1, search: undefined, status: 'open' }))
  })

  it('hides create for a read-only recruiter and shows an empty state', async () => {
    api.listJobs.mockResolvedValue(page([]))
    renderWithAuth(<JobListPage />, { user: USERS.recruiter })
    expect(await screen.findByText('No jobs yet')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /New job/ })).not.toBeInTheDocument()
  })

  it('shows an error with retry', async () => {
    api.listJobs.mockRejectedValue({ message: 'Server error' })
    renderWithAuth(<JobListPage />, { user: HR })
    expect(await screen.findByRole('alert')).toHaveTextContent('Server error')
  })
})

describe('JobFormPage', () => {
  it('creates a draft with skills and rounds in API units', async () => {
    api.createJob.mockResolvedValue({ id: 7 })
    at('/app/jobs/new', '/app/jobs/new', <JobFormPage />)
    fireEvent.change(screen.getByLabelText('Job title'), { target: { value: 'QA Engineer' } })
    const skills = screen.getByLabelText(/Skills/)
    fireEvent.change(skills, { target: { value: 'Selenium' } })
    fireEvent.keyDown(skills, { key: 'Enter' })
    fireEvent.change(screen.getByLabelText('Minimum experience (years)'), { target: { value: '1.5' } })
    fireEvent.change(screen.getByLabelText('Salary from (₹ per year, CTC)'), { target: { value: '500000' } })
    fireEvent.click(screen.getByLabelText('Aptitude test'))
    fireEvent.click(screen.getByLabelText('HR interview'))
    fireEvent.click(screen.getByRole('button', { name: 'Create draft' }))
    await waitFor(() => expect(api.createJob).toHaveBeenCalled())
    const body = api.createJob.mock.calls[0][0]
    expect(body).toMatchObject({
      title: 'QA Engineer', skills: [{ name: 'Selenium', required: true }], min_exp_months: 18,
      max_exp_months: null, salary_min: 500000,
      rounds: [{ round_type: 'aptitude', order: 1, pass_mark: 50 }, { round_type: 'hr_interview', order: 2, pass_mark: null }],
    })
    expect(await screen.findByText('moved')).toBeInTheDocument()
  })

  it('loads a job for editing and shows field errors from the API', async () => {
    api.getJob.mockResolvedValue(JOB)
    api.updateJob.mockRejectedValue({ message: 'Check the form', fields: { max_exp_months: ['Maximum experience must be at least the minimum.'] } })
    at('/app/jobs/5/edit', '/app/jobs/:id/edit', <JobFormPage />)
    expect(await screen.findByDisplayValue('Backend Developer (fictional)')).toBeInTheDocument()
    expect(screen.getByLabelText('Maximum experience (years)')).toHaveValue(5)
    fireEvent.click(screen.getByRole('button', { name: 'Save job' }))
    expect(await screen.findByText('Maximum experience must be at least the minimum.')).toBeInTheDocument()
    expect(api.updateJob).toHaveBeenCalledWith('5', expect.objectContaining({ min_exp_months: 24, max_exp_months: 60 }))
  })
})

describe('JobApprovalsPage', () => {
  it('approves a pending job', async () => {
    api.listJobs.mockResolvedValue(page([{ ...JOB, status: 'pending_approval' }]))
    api.approveJob.mockResolvedValue({})
    renderWithAuth(<JobApprovalsPage />, { user: HR })
    expect(api.listJobs).toHaveBeenCalledWith({ status: 'pending_approval', page: 1 })
    fireEvent.click(await screen.findByRole('button', { name: 'Approve' }))
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Approve' }))
    await waitFor(() => expect(api.approveJob).toHaveBeenCalledWith(5))
  })

  it('rejects only with a reason', async () => {
    api.listJobs.mockResolvedValue(page([{ ...JOB, status: 'pending_approval' }]))
    api.rejectJob.mockResolvedValue({})
    renderWithAuth(<JobApprovalsPage />, { user: HR })
    fireEvent.click(await screen.findByRole('button', { name: 'Reject' }))
    const dialog = screen.getByRole('dialog')
    expect(within(dialog).getByRole('button', { name: 'Reject' })).toBeDisabled()
    fireEvent.change(within(dialog).getByLabelText('Reason (required)'), { target: { value: 'Budget not approved' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Reject' }))
    await waitFor(() => expect(api.rejectJob).toHaveBeenCalledWith(5, 'Budget not approved'))
  })

  it('shows an empty state', async () => {
    api.listJobs.mockResolvedValue(page([]))
    renderWithAuth(<JobApprovalsPage />, { user: HR })
    expect(await screen.findByText('Nothing to approve')).toBeInTheDocument()
  })
})

describe('JobDetailPage', () => {
  it('shows the job, its applications and lists missing fields on submit', async () => {
    api.getJob.mockResolvedValue(JOB)
    api.listApplications.mockResolvedValue(page([{ id: 1, candidate_name: 'Kavya (fictional)', status: 'shortlisted', source_code: 'career-page', duplicate_match: '', applied_at: '2026-11-29T10:00:00Z' }]))
    api.submitJob.mockRejectedValue({ message: 'Complete the job before sending it for approval.', fields: { skills: 'Add at least one skill.' } })
    at('/app/jobs/5', '/app/jobs/:id', <JobDetailPage />)
    expect(await screen.findByRole('heading', { name: 'Backend Developer (fictional)' })).toBeInTheDocument()
    expect((await screen.findAllByText('Kavya (fictional)')).length).toBeGreaterThan(0)
    expect(api.listApplications).toHaveBeenCalledWith({ job: 5, page: 1 })
    expect(screen.queryByRole('button', { name: /Put on hold/ })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Send for approval/ }))
    expect(await screen.findByText('Add at least one skill.')).toBeInTheDocument()
  })

  it('closes an open job with a reason', async () => {
    api.getJob.mockResolvedValue({ ...JOB, status: 'open', career_url: 'http://localhost:5173/careers/acme/jobs/backend-developer' })
    api.listApplications.mockResolvedValue(page([]))
    api.closeJob.mockResolvedValue({})
    at('/app/jobs/5', '/app/jobs/:id', <JobDetailPage />)
    expect(await screen.findByRole('link', { name: /careers\/acme/ })).toHaveAttribute('href', '/careers/acme/jobs/backend-developer')
    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Close job' }))
    await waitFor(() => expect(api.closeJob).toHaveBeenCalledWith(5, 'filled', ''))
  })

  it('shows only read actions to a read-only recruiter', async () => {
    api.getJob.mockResolvedValue({ ...JOB, status: 'open' })
    at('/app/jobs/5', '/app/jobs/:id', <JobDetailPage />, USERS.recruiter)
    expect(await screen.findByRole('heading', { name: JOB.title })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Edit|Close|Put on hold/ })).not.toBeInTheDocument()
    expect(api.listApplications).not.toHaveBeenCalled()
  })

  it('shows an error state', async () => {
    api.getJob.mockRejectedValue({ message: 'Not found.' })
    at('/app/jobs/5', '/app/jobs/:id', <JobDetailPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Not found.')
  })
})

describe('BulkUploadPage', () => {
  afterEach(() => vi.useRealTimers())

  it('uploads CVs and polls until the batch is done', async () => {
    api.getJob.mockResolvedValue({ ...JOB, status: 'open' })
    api.bulkUpload.mockResolvedValue({ id: 3, status: 'processing', total: 2, created_count: 0, duplicate_count: 0, failed_count: 0, items: [] })
    api.getBulkUpload.mockResolvedValue({
      id: 3, status: 'done', total: 2, created_count: 1, duplicate_count: 1, failed_count: 0,
      items: [
        { id: 1, original_name: 'asha.pdf', status: 'created', error: '' },
        { id: 2, original_name: 'ravi.docx', status: 'linked', error: '' },
      ],
    })
    at('/app/jobs/5/bulk-upload', '/app/jobs/:id/bulk-upload', <BulkUploadPage />)
    const input = await screen.findByLabelText('CV files')
    const files = [new File(['%PDF'], 'asha.pdf', { type: 'application/pdf' }), new File(['x'], 'ravi.docx')]
    fireEvent.change(input, { target: { files } })
    vi.useFakeTimers({ shouldAdvanceTime: true })
    fireEvent.click(screen.getByRole('button', { name: 'Upload 2 CVs' }))
    await waitFor(() => expect(api.bulkUpload).toHaveBeenCalledWith('5', files, true))
    await act(async () => vi.advanceTimersByTimeAsync(2100))
    await waitFor(() => expect(api.getBulkUpload).toHaveBeenCalledWith(3))
    expect(await screen.findByText(/1 new · 1 duplicates/)).toBeInTheDocument()
    expect(screen.getAllByText('asha.pdf').length).toBeGreaterThan(0)
  })
})

describe('M2 route guards (full app)', () => {
  it('sends a recruiter without jobs.approve from approvals back to /app', async () => {
    renderWithAuth(<App />, { user: USERS.recruiter, route: '/app/jobs/approvals' })
    expect(await screen.findByText(/Welcome, Ravi Recruiter/)).toBeInTheDocument()
  })

  it('sends a candidate who opens the staff job list to the candidate portal', async () => {
    renderWithAuth(<App />, { user: USERS.candidate, route: '/app/jobs' })
    expect(await screen.findByText(/Hello, Kavya Candidate/)).toBeInTheDocument()
  })

  it('opens the public career page without signing in', async () => {
    api.listPublicJobs.mockResolvedValue(page([]))
    renderWithAuth(<App />, { auth: authValue(null), route: '/careers/acme-demo' })
    expect(await screen.findByText('No open positions right now')).toBeInTheDocument()
    expect(api.listPublicJobs).toHaveBeenCalledWith('acme-demo', expect.objectContaining({ page: 1 }))
  })
})
