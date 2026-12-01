import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import * as api from '../../api/hiring.js'
import * as storage from '../../api/aptitude.js'
import renderWithAuth, { USERS, page } from '../../test/renderWithAuth.jsx'
import MyOffersPage from './MyOffersPage.jsx'
import OfferAcceptPage from './OfferAcceptPage.jsx'
import OnboardingUploadPage from './OnboardingUploadPage.jsx'

vi.mock('../../api/hiring.js', () => ({
  myOffers: vi.fn(), myOffer: vi.fn(), requestAcceptCode: vi.fn(), acceptOffer: vi.fn(), declineOffer: vi.fn(),
  myDocuments: vi.fn(), documentUploadUrl: vi.fn(), confirmDocument: vi.fn(),
}))
vi.mock('../../api/aptitude.js', () => ({ uploadBlob: vi.fn() }))

const SENT = {
  id: 61, company: 'Acme Staffing (fictional)', job_title: 'Python Developer', designation: 'Python Developer', ctc: 900000,
  breakup: { Basic: 500000, HRA: 400000 }, joining_date: '2027-01-04', location: 'Pune', probation_months: 6, terms: '', status: 'sent',
  sent_at: '2026-11-30T10:00:00Z', valid_until: '2026-12-07', accepted_at: null, declined_at: null, pdf_url: '/api/v1/files/local/o/',
}
const at = (route, path, element) => renderWithAuth(<Routes><Route path={path} element={element} /></Routes>, { user: USERS.candidate, route })

beforeEach(() => vi.clearAllMocks())

describe('MyOffersPage', () => {
  it('lists my offers', async () => {
    api.myOffers.mockResolvedValue(page([SENT]))
    renderWithAuth(<MyOffersPage />, { user: USERS.candidate })
    expect(await screen.findByRole('link', { name: /Python Developer · Acme/ })).toHaveAttribute('href', '/portal/offers/61')
  })
})

describe('OfferAcceptPage', () => {
  it('shows the offer and accepts it with the emailed code', async () => {
    api.myOffer.mockResolvedValueOnce(SENT).mockResolvedValue({ ...SENT, status: 'accepted', accepted_at: '2026-12-01T10:00:00Z' })
    api.requestAcceptCode.mockResolvedValue({})
    api.acceptOffer.mockResolvedValue({})
    at('/portal/offers/61', '/portal/offers/:id', <OfferAcceptPage />)
    expect(await screen.findByText('₹9,00,000')).toBeInTheDocument()
    expect(screen.getByText('₹5,00,000')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Email me the code/ }))
    await waitFor(() => expect(api.requestAcceptCode).toHaveBeenCalledWith('61'))
    const accept = await screen.findByRole('button', { name: /Accept offer/ })
    fireEvent.change(screen.getByLabelText('6-digit code'), { target: { value: '12a34' } })
    expect(screen.getByLabelText('6-digit code')).toHaveValue('1234')
    expect(accept).toBeDisabled()
    fireEvent.change(screen.getByLabelText('6-digit code'), { target: { value: '123456' } })
    fireEvent.click(accept)
    await waitFor(() => expect(api.acceptOffer).toHaveBeenCalledWith('61', '123456'))
    expect(await screen.findByText(/You accepted this offer/)).toBeInTheDocument()
  })

  it('shows a wrong code and declines with a reason', async () => {
    api.myOffer.mockResolvedValue(SENT)
    api.requestAcceptCode.mockResolvedValue({})
    api.acceptOffer.mockRejectedValue({ message: 'The code is wrong or has expired.' })
    api.declineOffer.mockResolvedValue({})
    at('/portal/offers/61', '/portal/offers/:id', <OfferAcceptPage />)
    fireEvent.click(await screen.findByRole('button', { name: /Email me the code/ }))
    fireEvent.change(await screen.findByLabelText('6-digit code'), { target: { value: '000000' } })
    fireEvent.click(screen.getByRole('button', { name: /Accept offer/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The code is wrong or has expired.')
    fireEvent.click(screen.getByRole('button', { name: 'Decline this offer' }))
    const d = screen.getByRole('dialog')
    fireEvent.change(within(d).getByLabelText('Reason (required)'), { target: { value: 'Relocation is not possible' } })
    fireEvent.click(within(d).getByRole('button', { name: 'Decline' }))
    await waitFor(() => expect(api.declineOffer).toHaveBeenCalledWith('61', 'Relocation is not possible'))
  })
})

describe('OnboardingUploadPage', () => {
  it('uploads a document and re-uploads a rejected one', async () => {
    api.myDocuments.mockResolvedValue([
      { id: 1, kind: 'id_proof', label: 'ID proof', original_name: '', status: 'pending', reject_reason: '' },
      { id: 2, kind: 'bank', label: 'Bank details', original_name: 'bank.png', status: 'rejected', reject_reason: 'Not readable' },
      { id: 3, kind: 'photo', label: 'Photo', original_name: 'me.jpg', status: 'verified', reject_reason: '' },
    ])
    api.documentUploadUrl.mockResolvedValue({ url: '/x', method: 'PUT', headers: {}, path: 'companies/1/onboarding/501/id_proof-a.pdf' })
    storage.uploadBlob.mockResolvedValue('companies/1/onboarding/501/id_proof-a.pdf')
    api.confirmDocument.mockResolvedValue({})
    renderWithAuth(<OnboardingUploadPage />, { user: USERS.candidate })
    expect(await screen.findByText('Please upload again: Not readable')).toBeInTheDocument()
    expect(screen.queryByLabelText('Upload Photo')).not.toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Upload ID proof'), { target: { files: [new File(['%PDF'], 'aadhaar-fictional.pdf', { type: 'application/pdf' })] } })
    await waitFor(() => expect(api.confirmDocument).toHaveBeenCalledWith(1, 'companies/1/onboarding/501/id_proof-a.pdf', 'aadhaar-fictional.pdf'))
    expect(api.documentUploadUrl).toHaveBeenCalledWith(1, 'application/pdf')
  })

  it('refuses other file types before uploading', async () => {
    api.myDocuments.mockResolvedValue([{ id: 1, kind: 'id_proof', label: 'ID proof', original_name: '', status: 'pending', reject_reason: '' }])
    renderWithAuth(<OnboardingUploadPage />, { user: USERS.candidate })
    fireEvent.change(await screen.findByLabelText('Upload ID proof'), { target: { files: [new File(['x'], 'id.docx')] } })
    expect(await screen.findByRole('alert')).toHaveTextContent('Use a PDF, JPG or PNG file.')
    expect(api.documentUploadUrl).not.toHaveBeenCalled()
  })
})
