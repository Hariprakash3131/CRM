import { fireEvent, screen } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import { login, requestOtp, verifyOtp } from '../../api/auth.js'
import renderWithAuth, { USERS, authValue } from '../../test/renderWithAuth.jsx'
import OtpLoginPage from './OtpLoginPage.jsx'
import StaffLoginPage from './StaffLoginPage.jsx'

vi.mock('../../api/auth.js', () => ({ login: vi.fn(), requestOtp: vi.fn(), verifyOtp: vi.fn() }))

const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } })

describe('StaffLoginPage', () => {
  const tree = (
    <Routes>
      <Route path="/login" element={<StaffLoginPage />} />
      <Route path="/app" element={<p>staff home</p>} />
    </Routes>
  )

  it('signs in and opens the staff app', async () => {
    login.mockResolvedValue(USERS.admin)
    const signIn = vi.fn()
    renderWithAuth(tree, { route: '/login', auth: authValue(null, { signIn }) })
    type('Email', 'admin@acme.example.test')
    type('Password', 'secret-pass')
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('staff home')).toBeInTheDocument()
    expect(signIn).toHaveBeenCalledWith(USERS.admin)
  })

  it('shows the API error and asks for the company when needed', async () => {
    login.mockRejectedValue({ code: 'company_required', message: 'Choose a company.' })
    renderWithAuth(tree, { route: '/login', auth: authValue(null) })
    type('Email', 'x@example.test')
    type('Password', 'x')
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Choose a company.')
    expect(screen.getByLabelText('Company code')).toBeInTheDocument()
  })
})

describe('OtpLoginPage', () => {
  it('asks for a code by email, then signs the candidate in', async () => {
    requestOtp.mockResolvedValue()
    verifyOtp.mockResolvedValue(USERS.candidate)
    renderWithAuth(
      <Routes>
        <Route path="/portal/login" element={<OtpLoginPage portal="candidate" />} />
        <Route path="/portal" element={<p>candidate home</p>} />
      </Routes>,
      { route: '/portal/login?company=acme', auth: authValue(null) },
    )
    expect(screen.getByLabelText('Company code')).toHaveValue('acme')
    type('Email', 'kavya@example.test')
    fireEvent.click(screen.getByRole('button', { name: 'Email me a code' }))
    fireEvent.change(await screen.findByLabelText('Code'), { target: { value: '123456' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('candidate home')).toBeInTheDocument()
    expect(verifyOtp).toHaveBeenCalledWith({ company: 'acme', email: 'kavya@example.test', userType: 'candidate', code: '123456' })
  })

  it('shows a wrong-code error', async () => {
    requestOtp.mockResolvedValue()
    verifyOtp.mockRejectedValue({ code: 'otp_invalid', message: 'The code is wrong or has expired.' })
    renderWithAuth(<OtpLoginPage portal="client" />, { route: '/client/login', auth: authValue(null) })
    type('Company code', 'acme')
    type('Email', 'cara@example.test')
    fireEvent.click(screen.getByRole('button', { name: 'Email me a code' }))
    fireEvent.change(await screen.findByLabelText('Code'), { target: { value: '000000' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('wrong or has expired')
  })
})
