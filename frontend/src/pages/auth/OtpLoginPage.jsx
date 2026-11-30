import { useState } from 'react'
import { Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { requestOtp, verifyOtp } from '../../api/auth.js'
import useAuth from '../../auth/useAuth.js'
import { PORTAL_HOME } from '../../auth/permissions.js'
import Button from '../../components/ui/Button.jsx'
import FormInput from '../../components/ui/FormInput.jsx'

const TEXT = {
  client: { title: 'Client sign in', sub: 'For our hiring clients' },
  candidate: { title: 'Candidate sign in', sub: 'See your applications, tests, interviews and offers' },
}

// Two steps: email → 6-digit code by email (client and candidate portals have no passwords).
export default function OtpLoginPage({ portal }) {
  const { user, signIn } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [params] = useSearchParams()
  const [step, setStep] = useState('email')
  const [form, setForm] = useState({ company: params.get('company') || '', email: '', code: '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to={PORTAL_HOME[user.user_type] || '/'} replace />

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const sendCode = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await requestOtp({ company: form.company.trim(), email: form.email.trim(), userType: portal })
      setStep('code')
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  const verify = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const me = await verifyOtp({
        company: form.company.trim(),
        email: form.email.trim(),
        userType: portal,
        code: form.code.trim(),
      })
      signIn(me)
      navigate(location.state?.from || PORTAL_HOME[portal], { replace: true })
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form
      onSubmit={step === 'email' ? sendCode : verify}
      className="w-full max-w-sm rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
    >
      <h1 className="text-xl font-semibold text-slate-900">{TEXT[portal].title}</h1>
      <p className="mt-1 mb-5 text-sm text-slate-500">{TEXT[portal].sub}</p>
      <div className="flex flex-col gap-4">
        {step === 'email' ? (
          <>
            <FormInput label="Company code" required value={form.company} onChange={set('company')} hint="From the link in your email" />
            <FormInput label="Email" type="email" autoComplete="email" required value={form.email} onChange={set('email')} />
          </>
        ) : (
          <>
            <p className="text-sm text-slate-600">
              If <b>{form.email}</b> has an account, a 6-digit code is on its way. It works for 10 minutes.
            </p>
            <FormInput
              label="Code"
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="\d{6}"
              maxLength={6}
              required
              value={form.code}
              onChange={set('code')}
            />
          </>
        )}
        {error && (
          <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
            {error.message}
          </p>
        )}
        <Button type="submit" busy={busy} className="w-full">
          {step === 'email' ? 'Email me a code' : 'Sign in'}
        </Button>
        {step === 'code' && (
          <button type="button" onClick={() => setStep('email')} className="text-sm text-indigo-600 hover:underline">
            Use a different email
          </button>
        )}
      </div>
    </form>
  )
}
