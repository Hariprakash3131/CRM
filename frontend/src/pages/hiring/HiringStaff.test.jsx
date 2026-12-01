import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import * as api from '../../api/hiring.js'
import * as candApi from '../../api/candidates.js'
import App from '../../App.jsx'
import { renderLetter } from '../../config/hiring.js'
import renderWithAuth, { USERS, page } from '../../test/renderWithAuth.jsx'
import HRInterviewPage from './HRInterviewPage.jsx'
import JoiningsPage from './JoiningsPage.jsx'
import OfferEditorPage from './OfferEditorPage.jsx'
import OfferListPage from './OfferListPage.jsx'
import OnboardingPage from './OnboardingPage.jsx'

vi.mock('../../api/hiring.js', () => ({
  getApplication: vi.fn(), getHireConfidence: vi.fn(), listHRFeedback: vi.fn(), saveHRFeedback: vi.fn(), shareWithClient: vi.fn(),
  listOfferTemplates: vi.fn(), listOffers: vi.fn(), getOffer: vi.fn(), createOffer: vi.fn(), updateOffer: vi.fn(), submitOffer: vi.fn(),
  approveOffer: vi.fn(), sendOffer: vi.fn(), withdrawOffer: vi.fn(), nextBest: vi.fn(), offerPdf: vi.fn(),
  listDocuments: vi.fn(), verifyDocument: vi.fn(), documentFile: vi.fn(), listJoinings: vi.fn(), updateJoining: vi.fn(),
}))
vi.mock('../../api/candidates.js', () => ({ getTimeline: vi.fn() }))
vi.mock('../../api/platform.js', () => ({
  listNotifications: vi.fn(async () => ({ count: 0, next: null, previous: null, results: [] })),
}))

const all = ['all']
const HR = {
  ...USERS.admin, id: 9, full_name: 'Hema HR Manager',
  permissions: {
    'interviews.read': all, 'interviews.approve': all, 'candidates.update': all, 'offers.read': all, 'offers.create': all,
    'offers.update': all, 'offers.approve': all, 'onboarding.read': all, 'onboarding.update': all, 'onboarding.approve': all,
  },
}
const RECRUITER = { ...USERS.recruiter, permissions: { 'offers.read': ['own'], 'offers.create': ['own'], 'offers.update': ['own'] } }

const APP = { id: 501, job: 22, job_title: 'Python Developer', candidate: 180, candidate_name: 'Priya (fictional)', status: 'hr_interview' }
const HC = {
  id: 3, application: 501, score: 82, recommendation: 'hire', summary: 'Strong all round.', strengths: ['Django depth'], risks: ['Notice period 60 days'],
  evidence: ['Round 2: 4/4 hidden cases passed.'], created_at: '2026-11-30T10:00:00Z', rounds: { screening_score: 73, aptitude_percent: 80, round1_score: 78, round2_percent: 100 }, pdf_url: null,
}
const OFFER = {
  id: 61, application: 501, candidate_name: 'Priya (fictional)', template: null, designation: 'Python Developer', ctc: 900000, breakup: { Basic: 500000, HRA: 400000 },
  joining_date: '2027-01-04', location: 'Pune', probation_months: 6, terms: 'Fictional terms.', status: 'pending_approval', valid_until: null, sent_at: null,
}

const at = (route, path, element, user = HR) =>
  renderWithAuth(<Routes><Route path={path} element={element} /><Route path="*" element={<p>moved</p>} /></Routes>, { user, route })

beforeEach(() => vi.clearAllMocks())

describe('renderLetter', () => {
  it('fills the template, escapes values and strips scripts and handlers', () => {
    const out = renderLetter('<p onclick="x()">Dear {{ name }}</p><script>alert(1)</script>{% if breakup %}<table>{% for row in breakup %}<tr>{{ row.0 }}</tr>{% endfor %}</table>{% endif %}', { name: '<b>Asha</b>', breakup: [['Basic', '5,00,000']] })
    expect(out).toContain('Dear &lt;b&gt;Asha&lt;/b&gt;')
    expect(out).toContain('<td>Basic</td><td>5,00,000</td>')
    expect(out).not.toMatch(/script|onclick/)
  })
})

describe('HRInterviewPage', () => {
  it('shows Hire Confidence with evidence and history, and saves a decision only with a long enough reason', async () => {
    api.getApplication.mockResolvedValue(APP)
    api.getHireConfidence.mockResolvedValue(HC)
    api.listHRFeedback.mockResolvedValue(page([]))
    candApi.getTimeline.mockResolvedValue(page([{ id: 1, kind: 'status_changed', title: 'Round 2 passed', payload: {}, actor_name: 'Ravi', created_at: '2026-11-29T10:00:00Z' }]))
    api.saveHRFeedback.mockResolvedValue({})
    at('/app/hr-interview/501', '/app/hr-interview/:applicationId', <HRInterviewPage />)
    expect(await screen.findByRole('img', { name: 'Hire Confidence 82 out of 100' })).toBeInTheDocument()
    expect(screen.getByText('Hire')).toBeInTheDocument()
    expect(screen.getByText('Round 2: 4/4 hidden cases passed.')).toBeInTheDocument()
    expect(await screen.findByText('Round 2 passed')).toBeInTheDocument()
    expect(api.getHireConfidence).toHaveBeenCalledWith(180, '501')
    const save = screen.getByRole('button', { name: 'Save decision' })
    fireEvent.change(screen.getByLabelText(/Reason \(required/), { target: { value: 'too short' } })
    expect(save).toBeDisabled()
    fireEvent.change(screen.getByLabelText(/Reason \(required/), { target: { value: 'Clear Django depth; client approved' } })
    fireEvent.click(save)
    await waitFor(() => expect(api.saveHRFeedback).toHaveBeenCalledWith({ application: 501, decision: 'selected', reason: 'Clear Django depth; client approved', notes: '' }))
  })

  it('shows API errors from the HR guard', async () => {
    api.getApplication.mockResolvedValue(APP)
    api.getHireConfidence.mockResolvedValue(HC)
    api.listHRFeedback.mockResolvedValue(page([]))
    candApi.getTimeline.mockResolvedValue(page([]))
    api.saveHRFeedback.mockRejectedValue({ message: 'Check the form', fields: { reason: ['Explain the decision, not the process.'] } })
    at('/app/hr-interview/501', '/app/hr-interview/:applicationId', <HRInterviewPage />)
    fireEvent.change(await screen.findByLabelText(/Reason \(required/), { target: { value: 'Interview done today' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save decision' }))
    expect(await screen.findByText('Explain the decision, not the process.')).toBeInTheDocument()
  })
})

describe('Offers', () => {
  it('lists offers with a status filter', async () => {
    api.listOffers.mockResolvedValue(page([OFFER]))
    renderWithAuth(<OfferListPage />, { user: HR })
    expect((await screen.findAllByText('Priya (fictional)')).length).toBeGreaterThan(0)
    fireEvent.change(screen.getByLabelText('Offer status'), { target: { value: 'sent' } })
    await waitFor(() => expect(api.listOffers).toHaveBeenLastCalledWith({ page: 1, status: 'sent' }))
  })

  it('creates a draft whose breakup must add up to the CTC, with a live preview', async () => {
    api.getApplication.mockResolvedValue({ ...APP, status: 'selected' })
    api.listOfferTemplates.mockResolvedValue(page([]))
    api.createOffer.mockResolvedValue({ id: 62 })
    at('/app/offers/new?application=501', '/app/offers/new', <OfferEditorPage />)
    fireEvent.change(await screen.findByLabelText('Designation'), { target: { value: 'Python Developer' } })
    fireEvent.change(screen.getByLabelText('CTC (₹ per year)'), { target: { value: '900000' } })
    fireEvent.change(screen.getByLabelText('Joining date'), { target: { value: '2027-01-04' } })
    expect(screen.getByRole('button', { name: 'Save draft' })).toBeDisabled() // location is required by the API
    fireEvent.change(screen.getByLabelText('Location'), { target: { value: 'Pune' } })
    fireEvent.click(screen.getByRole('button', { name: /Add component/ }))
    fireEvent.change(screen.getByLabelText('Component 1'), { target: { value: 'Basic' } })
    fireEvent.change(screen.getByLabelText('Amount 1'), { target: { value: '500000' } })
    expect(screen.getByText(/CTC is ₹9,00,000/)).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Amount 1'), { target: { value: '900000' } })
    expect(screen.getByText(/Total ₹9,00,000 ✓/)).toBeInTheDocument()
    expect(screen.getByText(/We are pleased to offer you the position of/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Save draft' }))
    await waitFor(() => expect(api.createOffer).toHaveBeenCalledWith(expect.objectContaining({
      application: 501, designation: 'Python Developer', ctc: 900000, breakup: { Basic: 900000 }, joining_date: '2027-01-04', location: 'Pune', template: null,
    })))
    expect(await screen.findByText('moved')).toBeInTheDocument()
  })

  it('lets an HR Manager approve a pending offer but not a recruiter', async () => {
    api.getOffer.mockResolvedValue(OFFER)
    api.getApplication.mockResolvedValue(APP)
    api.listOfferTemplates.mockResolvedValue(page([]))
    api.approveOffer.mockResolvedValue({})
    const { unmount } = at('/app/offers/61', '/app/offers/:id', <OfferEditorPage />, RECRUITER)
    expect(await screen.findByText('Python Developer', { selector: 'span' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Approve/ })).not.toBeInTheDocument()
    expect(screen.getByLabelText('Designation')).toBeDisabled()
    unmount()
    at('/app/offers/61', '/app/offers/:id', <OfferEditorPage />)
    fireEvent.click(await screen.findByRole('button', { name: /Approve/ }))
    await waitFor(() => expect(api.approveOffer).toHaveBeenCalledWith('61'))
  })

  it('shows next-best candidates for a declined offer', async () => {
    api.getOffer.mockResolvedValue({ ...OFFER, status: 'declined', decline_reason: 'Accepted another offer' })
    api.getApplication.mockResolvedValue(APP)
    api.listOfferTemplates.mockResolvedValue(page([]))
    api.nextBest.mockResolvedValue([{ application: 502, candidate: 181, candidate_name: 'Arjun (fictional)', status: 'round2_passed', score: 71.5, basis: 'round_results', rounds: {} }])
    at('/app/offers/61', '/app/offers/:id', <OfferEditorPage />)
    expect(await screen.findByText(/Declined: Accepted another offer/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Next-best candidates' }))
    expect(await screen.findByRole('link', { name: 'Arjun (fictional)' })).toHaveAttribute('href', '/app/hr-interview/502')
  })
})

describe('Onboarding', () => {
  it('lists joinings', async () => {
    api.listJoinings.mockResolvedValue(page([{ id: 4, application: 501, candidate_name: 'Priya (fictional)', joining_date: '2027-01-04', status: 'pending', joined_on: null }]))
    renderWithAuth(<JoiningsPage />, { user: HR })
    expect((await screen.findAllByText('Priya (fictional)')).length).toBeGreaterThan(0)
  })

  it('verifies a document, rejects one with a reason and confirms joining', async () => {
    api.getApplication.mockResolvedValue({ ...APP, status: 'offer_accepted' })
    api.listDocuments.mockResolvedValue([
      { id: 1, application: 501, kind: 'id_proof', label: 'ID proof', original_name: 'id.pdf', status: 'uploaded', reject_reason: '', uploaded_at: '2026-11-30T10:00:00Z' },
      { id: 2, application: 501, kind: 'bank', label: 'Bank details', original_name: 'bank.png', status: 'uploaded', reject_reason: '', uploaded_at: '2026-11-30T10:00:00Z' },
    ])
    api.listJoinings.mockResolvedValue(page([{ id: 4, application: 501, candidate_name: 'Priya (fictional)', joining_date: '2027-01-04', status: 'pending', joined_on: null }]))
    api.verifyDocument.mockResolvedValue({})
    api.updateJoining.mockResolvedValue({})
    at('/app/onboarding/501', '/app/onboarding/:applicationId', <OnboardingPage />)
    fireEvent.click((await screen.findAllByRole('button', { name: /Verify/ }))[0])
    await waitFor(() => expect(api.verifyDocument).toHaveBeenCalledWith(1, 'verified'))
    fireEvent.click(screen.getAllByRole('button', { name: 'Reject' })[1])
    const d = screen.getByRole('dialog')
    fireEvent.change(within(d).getByLabelText('Reason (required)'), { target: { value: 'Account number is not readable' } })
    fireEvent.click(within(d).getByRole('button', { name: 'Reject' }))
    await waitFor(() => expect(api.verifyDocument).toHaveBeenCalledWith(2, 'rejected', 'Account number is not readable'))
    fireEvent.change(await screen.findByLabelText('Status'), { target: { value: 'confirmed' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save joining' }))
    await waitFor(() => expect(api.updateJoining).toHaveBeenCalledWith(4, { status: 'confirmed', joining_date: '2027-01-04', reason: '' }))
  })
})

describe('M7 staff route guards (full app)', () => {
  it('keeps the HR interview page for interviews.approve', async () => {
    renderWithAuth(<App />, { user: RECRUITER, route: '/app/hr-interview/501' })
    expect(await screen.findByText(/Welcome, Ravi Recruiter/)).toBeInTheDocument()
  })

  it('sends a client who opens staff offers to the client portal', async () => {
    renderWithAuth(<App />, { user: USERS.client, route: '/app/offers' })
    expect(await screen.findByText(/Hello, Cara Client/)).toBeInTheDocument()
  })
})
