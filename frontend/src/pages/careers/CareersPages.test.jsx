import { fireEvent, screen, waitFor } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import * as api from '../../api/jobs.js'
import renderWithAuth, { authValue, page } from '../../test/renderWithAuth.jsx'
import ApplyPage from './ApplyPage.jsx'
import CareerPage from './CareerPage.jsx'
import PublicJobPage from './PublicJobPage.jsx'

vi.mock('../../api/jobs.js', () => ({ listPublicJobs: vi.fn(), getPublicJob: vi.fn(), applyToJob: vi.fn() }))

const JOB = {
  slug: 'backend-developer', title: 'Backend Developer (fictional)', company: 'Acme Staffing (fictional)',
  description: 'Build APIs.', skills: ['Python', 'Django'], min_exp_months: 24, max_exp_months: 60,
  qualification: 'B.E.', location: 'Pune', work_mode: 'hybrid', openings: 2,
  rounds: ['Aptitude test', 'HR interview'], published_at: '2026-11-30T09:00:00Z',
}

const visit = (route, path, element) =>
  renderWithAuth(<Routes><Route path={path} element={element} /></Routes>, { auth: authValue(null), route })

beforeEach(() => vi.clearAllMocks())

describe('CareerPage', () => {
  it('lists open jobs and keeps the feed source in links', async () => {
    api.listPublicJobs.mockResolvedValue(page([JOB]))
    visit('/careers/acme?source=naukri', '/careers/:company', <CareerPage />)
    expect(await screen.findByText('Careers at Acme Staffing (fictional)')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Backend Developer/ })).toHaveAttribute('href', '/careers/acme/jobs/backend-developer?source=naukri')
    fireEvent.change(screen.getByLabelText('Work mode'), { target: { value: 'remote' } })
    await waitFor(() => expect(api.listPublicJobs).toHaveBeenLastCalledWith('acme', { page: 1, search: undefined, location: undefined, work_mode: 'remote' }))
  })

  it('says when the company has no career page', async () => {
    api.listPublicJobs.mockRejectedValue({ status: 404, message: 'Not found.' })
    visit('/careers/nope', '/careers/:company', <CareerPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('This career page does not exist.')
  })
})

describe('PublicJobPage', () => {
  it('shows the job with hiring steps and an apply link', async () => {
    api.getPublicJob.mockResolvedValue(JOB)
    visit('/careers/acme/jobs/backend-developer', '/careers/:company/jobs/:slug', <PublicJobPage />)
    expect(await screen.findByRole('heading', { name: JOB.title })).toBeInTheDocument()
    expect(screen.getByText('Aptitude test')).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: 'Apply now' })[0]).toHaveAttribute('href', '/careers/acme/jobs/backend-developer/apply')
  })

  it('says when the job is closed', async () => {
    api.getPublicJob.mockRejectedValue({ status: 404, message: 'Not found.' })
    visit('/careers/acme/jobs/old', '/careers/:company/jobs/:slug', <PublicJobPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('This job is no longer open.')
  })
})

describe('ApplyPage', () => {
  const fill = async () => {
    fireEvent.change(await screen.findByLabelText('Full name'), { target: { value: 'Meera Test (fictional)' } })
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'meera@example.test' } })
    fireEvent.change(screen.getByLabelText('Mobile number'), { target: { value: '9876543210' } })
    fireEvent.change(screen.getByLabelText('CV'), { target: { files: [new File(['%PDF'], 'meera.pdf', { type: 'application/pdf' })] } })
  }

  it('needs consent, then submits the form with the feed source', async () => {
    api.getPublicJob.mockResolvedValue(JOB)
    api.applyToJob.mockResolvedValue({ reference: 'APP-00042', status: 'received', message: 'Thank you. We have emailed you a confirmation.' })
    visit('/careers/acme/jobs/backend-developer/apply?source=naukri', '/careers/:company/jobs/:slug/apply', <ApplyPage />)
    await fill()
    const submit = screen.getByRole('button', { name: 'Submit application' })
    expect(submit).toBeDisabled()
    fireEvent.click(screen.getByRole('checkbox'))
    fireEvent.click(submit)
    await waitFor(() => expect(api.applyToJob).toHaveBeenCalled())
    const [company, slug, fields] = api.applyToJob.mock.calls[0]
    expect([company, slug]).toEqual(['acme', 'backend-developer'])
    expect(fields).toMatchObject({ full_name: 'Meera Test (fictional)', phone: '9876543210', source: 'naukri', consent_data_use: 'true' })
    expect(fields.cv.name).toBe('meera.pdf')
    expect(await screen.findByText('APP-00042')).toBeInTheDocument()
  })

  it('explains a duplicate application', async () => {
    api.getPublicJob.mockResolvedValue(JOB)
    api.applyToJob.mockRejectedValue({ status: 409, code: 'already_applied', message: 'Already applied.' })
    visit('/careers/acme/jobs/backend-developer/apply', '/careers/:company/jobs/:slug/apply', <ApplyPage />)
    await fill()
    fireEvent.click(screen.getByRole('checkbox'))
    fireEvent.click(screen.getByRole('button', { name: 'Submit application' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('You have already applied for this job.')
  })
})
