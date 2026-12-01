import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import * as api from '../../api/reports.js'
import * as jobsApi from '../../api/jobs.js'
import App from '../../App.jsx'
import { presetRange } from '../../components/reports/FilterBar.jsx'
import renderWithAuth, { USERS, page } from '../../test/renderWithAuth.jsx'
import DashboardPage from './DashboardPage.jsx'
import LiveFunnelPage, { REFRESH_MS } from './LiveFunnelPage.jsx'
import ReportPage from './ReportPage.jsx'

vi.mock('../../api/reports.js', () => ({
  getOverview: vi.fn(), getFunnel: vi.fn(), getTimeToHire: vi.fn(), getCostPerHire: vi.fn(), getSources: vi.fn(),
  getRecruiters: vi.fn(), getIntegrity: vi.fn(), getForecast: vi.fn(), getDropOffRisk: vi.fn(),
  listClients: vi.fn(), listSourcesForFilter: vi.fn(), exportReport: vi.fn(),
}))
vi.mock('../../api/jobs.js', () => ({ listJobs: vi.fn() }))
vi.mock('../../api/platform.js', () => ({
  listNotifications: vi.fn(async () => ({ count: 0, next: null, previous: null, results: [] })),
}))

const all = ['all']
const MANAGER = { ...USERS.admin, id: 9, full_name: 'Mona Management', permissions: { 'reports.read': all, 'reports.export': all } }
const RECRUITER = { ...USERS.recruiter, permissions: { 'reports.read': ['own'] } }

const FUNNEL = [
  { stage: 'applied', applications: 31 }, { stage: 'screened', applications: 28 }, { stage: 'shortlisted', applications: 25 },
  { stage: 'aptitude_passed', applications: 10 }, { stage: 'joined', applications: 3 },
]
const SOURCES = [{ source_id: 106, source: 'WhatsApp', kind: 'whatsapp', applications: 8, shortlisted: 8, hires: 2, shortlist_rate: 100 }]
const OVERVIEW = {
  open_jobs: 3, open_positions: 5, applications_today: 0, applications_week: 1, applications: 31, funnel: FUNNEL,
  shortlist_rate: 89.29, aptitude_pass_rate: 100, average_scores: { screening: 71.89, aptitude: 67.1, round1: 74.9, round2: 75.5 },
  interviews_today: 1, offers: { accepted: 4, declined: 1, expired: 0, sent: 6 }, joinings: 3,
  time_to_hire_days: { average: 23, median: 22 }, cost_per_hire: { total_cost: 105000, hires: 3, cost_per_hire: 35000 },
  integrity_flags_pending: 3, top_sources: SOURCES, as_of: '2026-12-01',
}

beforeEach(() => {
  vi.clearAllMocks()
  jobsApi.listJobs.mockResolvedValue(page([{ id: 22, title: 'Python Developer' }]))
  api.listClients.mockResolvedValue(page([{ id: 5, name: 'Initech (fictional)' }]))
  api.listSourcesForFilter.mockResolvedValue(page([{ id: 106, name: 'WhatsApp' }]))
})

describe('presetRange', () => {
  it('turns "last 7 days" into a 7-day date range ending today', () => {
    const { date_from, date_to } = presetRange('7')
    expect((new Date(date_to) - new Date(date_from)) / 86400000).toBe(6)
    expect(presetRange('')).toEqual({})
  })
})

describe('DashboardPage', () => {
  it('shows KPI tiles, the funnel as a table and refilters by job and period', async () => {
    api.getOverview.mockResolvedValue(OVERVIEW)
    renderWithAuth(<DashboardPage />, { user: MANAGER })
    expect(await screen.findByText('₹35,000')).toBeInTheDocument()
    expect(screen.getByText('22 days')).toBeInTheDocument()
    expect(screen.getByText('89.3%')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Integrity reviews waiting/ })).toHaveAttribute('href', '/app/proctoring/review')
    const funnelCard = screen.getByRole('heading', { name: 'Hiring funnel' }).closest('section')
    fireEvent.click(within(funnelCard).getByRole('button', { name: /Show table/ }))
    const table = within(funnelCard).getByRole('table')
    expect(within(table).getByText('Aptitude passed')).toBeInTheDocument()
    expect(within(table).getByText('40%')).toBeInTheDocument() // 10 of 25 moved on
    fireEvent.change(await screen.findByLabelText('Job'), { target: { value: '22' } })
    await waitFor(() => expect(api.getOverview).toHaveBeenLastCalledWith(expect.objectContaining({ job: '22' })))
    fireEvent.change(screen.getByLabelText('Period'), { target: { value: '30' } })
    await waitFor(() => expect(api.getOverview).toHaveBeenLastCalledWith(expect.objectContaining({ date_from: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/), job: '22' })))
  })

  it('downloads an Excel export with the current filters', async () => {
    api.getOverview.mockResolvedValue(OVERVIEW)
    api.exportReport.mockResolvedValue({ blob: new Blob(['x']), filename: 'overview.xlsx' })
    URL.createObjectURL = vi.fn(() => 'blob:x')
    URL.revokeObjectURL = vi.fn()
    renderWithAuth(<DashboardPage />, { user: MANAGER })
    fireEvent.click(await screen.findByRole('button', { name: /Excel/ }))
    await waitFor(() => expect(api.exportReport).toHaveBeenCalledWith('overview', expect.any(Object), 'xlsx'))
    expect(URL.createObjectURL).toHaveBeenCalled()
  })

  it('my dashboard asks for my own numbers and hides export without the permission', async () => {
    api.getOverview.mockResolvedValue(OVERVIEW)
    renderWithAuth(<DashboardPage mine />, { user: RECRUITER })
    expect(await screen.findByRole('heading', { name: 'My dashboard' })).toBeInTheDocument()
    expect(api.getOverview).toHaveBeenCalledWith(expect.objectContaining({ recruiter: 2 }))
    expect(screen.queryByRole('button', { name: /Excel|PDF/ })).not.toBeInTheDocument()
  })

  it('shows an error state', async () => {
    api.getOverview.mockRejectedValue({ message: 'Server error' })
    renderWithAuth(<DashboardPage />, { user: MANAGER })
    expect(await screen.findByRole('alert')).toHaveTextContent('Server error')
  })
})

describe('LiveFunnelPage', () => {
  afterEach(() => vi.useRealTimers())

  it('points out the biggest drop and refreshes every minute', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    api.getFunnel.mockResolvedValue(FUNNEL)
    renderWithAuth(<LiveFunnelPage />, { user: MANAGER })
    expect(await screen.findByText(/Biggest drop: only 30% move on to/)).toBeInTheDocument()
    const calls = api.getFunnel.mock.calls.length
    await act(async () => vi.advanceTimersByTimeAsync(REFRESH_MS + 50))
    await waitFor(() => expect(api.getFunnel.mock.calls.length).toBeGreaterThan(calls))
  })

  it('shows an empty state for a period without applications', async () => {
    api.getFunnel.mockResolvedValue([{ stage: 'applied', applications: 0 }])
    renderWithAuth(<LiveFunnelPage />, { user: MANAGER })
    expect(await screen.findByText('No applications in this period')).toBeInTheDocument()
  })
})

const report = (name, user = MANAGER) =>
  renderWithAuth(<Routes><Route path="/app/reports/:name" element={<ReportPage />} /></Routes>, { user, route: `/app/reports/${name}` })

describe('ReportPage', () => {
  it('sources: table view and export', async () => {
    api.getSources.mockResolvedValue(SOURCES)
    report('sources')
    expect(await screen.findByRole('heading', { name: 'Source quality' })).toBeInTheDocument()
    fireEvent.click(screen.getAllByRole('button', { name: /Show table/ })[0])
    expect(within(screen.getByRole('table')).getByText('WhatsApp')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /PDF/ })).toBeInTheDocument()
  })

  it('recruiters: keeps people with the same name apart', async () => {
    api.getRecruiters.mockResolvedValue([
      { recruiter_id: 110, recruiter: 'Recruiter (Acme demo)', jobs_owned: 2, applications: 20, shortlisted: 15, hires: 3, shortlist_rate: 75, avg_time_to_hire_days: 23 },
      { recruiter_id: 111, recruiter: 'Recruiter (Acme demo)', jobs_owned: 1, applications: 10, shortlisted: 9, hires: 0, shortlist_rate: 90, avg_time_to_hire_days: null },
    ])
    report('recruiters')
    expect((await screen.findAllByText('Recruiter (Acme demo) #110')).length).toBeGreaterThan(0)
    expect(screen.getAllByText('23 days').length).toBeGreaterThan(0)
  })

  it('clients: picks the first client and loads its numbers', async () => {
    api.getOverview.mockResolvedValue({ ...OVERVIEW, open_jobs: 1 })
    report('clients')
    await waitFor(() => expect(api.getOverview).toHaveBeenCalledWith(expect.objectContaining({ client: '5' })))
    expect(await screen.findByText('Initech (fictional)')).toBeInTheDocument()
  })

  it('drop-off risk: status shown with icon and word, filter by level', async () => {
    api.getDropOffRisk.mockResolvedValue({
      rule: 'days in stage ÷ expected days', high: 1, medium: 1,
      applications: [
        { application_id: 171, job_id: 22, status: 'applied', days_in_status: 38, expected_days: 3, risk: 'high', why: '38 days at applied; usually under 3.' },
        { application_id: 172, job_id: 22, status: 'screened', days_in_status: 4, expected_days: 3, risk: 'medium', why: '4 days at screened; usually under 3.' },
      ],
    })
    report('drop-off-risk')
    expect(await screen.findByText(/38 days at applied/)).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Risk level'), { target: { value: 'high' } })
    expect(screen.queryByText(/4 days at screened/)).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Application #171' })).toHaveAttribute('href', '/app/hr-interview/171')
  })

  it('forecast, integrity and time/cost render their data', async () => {
    api.getForecast.mockResolvedValue({ median_days_to_hire: 22, based_on_hires: 3, basis: 'Median of 3 past hires.', jobs: [{ job_id: 22, job: 'Python Developer', openings: 2, published_date: '2026-10-16', expected_fill_date: '2026-11-07', days_left: 0, overdue: true }] })
    const { unmount } = report('forecast')
    expect(await screen.findByText('Overdue')).toBeInTheDocument()
    unmount()
    api.getIntegrity.mockResolvedValue({ pending: 1, attempts: [{ attempt_id: 121, application_id: 193, job_id: 24, status: 'frozen', strikes: 3, integrity_score: 50 }] })
    const r2 = report('integrity')
    expect(await screen.findByRole('link', { name: 'Test #121' })).toHaveAttribute('href', '/app/aptitude/attempts/121')
    r2.unmount()
    api.getTimeToHire.mockResolvedValue({ hires: 3, average: 23, median: 22 })
    api.getCostPerHire.mockResolvedValue({ total_cost: 105000, hires: 3, cost_per_hire: 35000, jobs: [{ job_id: 24, job: 'Data Analyst', total_cost: 35000, hires: 2, cost_per_hire: 17500 }] })
    report('time-to-hire')
    expect(await screen.findByText('₹1,05,000')).toBeInTheDocument()
  })

  it('says when a report does not exist', () => {
    report('nope')
    expect(screen.getByRole('alert')).toHaveTextContent('There is no report with that name.')
  })
})

describe('M8 route guards (full app)', () => {
  it('sends a user without reports.read back to /app', async () => {
    renderWithAuth(<App />, { user: { ...USERS.recruiter, permissions: {} }, route: '/app/dashboard' })
    expect(await screen.findByText(/Welcome, Ravi Recruiter/)).toBeInTheDocument()
  })

  it('sends a candidate to the candidate portal', async () => {
    renderWithAuth(<App />, { user: USERS.candidate, route: '/app/reports/sources' })
    expect(await screen.findByText(/Hello, Kavya Candidate/)).toBeInTheDocument()
  })
})
