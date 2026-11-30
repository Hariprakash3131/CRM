import { useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { login } from '../../api/auth.js'
import useAuth from '../../auth/useAuth.js'
import { PORTAL_HOME } from '../../auth/permissions.js'
import Button from '../../components/ui/Button.jsx'
import FormInput from '../../components/ui/FormInput.jsx'

export default function StaffLoginPage() {
  const { user, signIn } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [form, setForm] = useState({ email: '', password: '', company: '' })
  const [needCompany, setNeedCompany] = useState(false)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to={PORTAL_HOME[user.user_type] || '/app'} replace />

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const me = await login(form)
      signIn(me)
      navigate(location.state?.from || PORTAL_HOME[me.user_type] || '/app', { replace: true })
    } catch (err) {
      if (err.code === 'company_required') setNeedCompany(true)
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="w-full max-w-sm rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <h1 className="text-xl font-semibold text-slate-900">Staff sign in</h1>
      <p className="mt-1 mb-5 text-sm text-slate-500">Recruiters, HR and admins</p>
      <div className="flex flex-col gap-4">
        <FormInput label="Email" type="email" autoComplete="username" required value={form.email} onChange={set('email')} />
        <FormInput
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          value={form.password}
          onChange={set('password')}
        />
        {needCompany && (
          <FormInput
            label="Company code"
            hint="Your email is used in more than one company"
            required
            value={form.company}
            onChange={set('company')}
          />
        )}
        {error && (
          <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
            {error.message}
          </p>
        )}
        <Button type="submit" busy={busy} className="w-full">
          Sign in
        </Button>
      </div>
    </form>
  )
}
