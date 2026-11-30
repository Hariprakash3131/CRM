import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { applyToJob, getPublicJob } from '../../api/jobs.js'
import useAsync from '../../hooks/useAsync.js'
import Button from '../../components/ui/Button.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FileUpload from '../../components/ui/FileUpload.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import Spinner from '../../components/ui/Spinner.jsx'

const MAX_BYTES = 5 * 1024 * 1024

export default function ApplyPage() {
  const { company, slug } = useParams()
  const [params] = useSearchParams()
  const job = useAsync(() => getPublicJob(company, slug), [company, slug])
  const [form, setForm] = useState({ full_name: '', email: '', phone: '', referred_by: '' })
  const [cv, setCv] = useState([])
  const [consent, setConsent] = useState(false)
  const [errors, setErrors] = useState({})
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(null)
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErrors({})
    setMessage('')
    try {
      setDone(await applyToJob(company, slug, {
        ...form,
        cv: cv[0],
        source: params.get('source') || undefined,
        consent_data_use: consent ? 'true' : 'false',
      }))
    } catch (err) {
      setErrors(err.fields || {})
      setMessage(err.code === 'already_applied' ? 'You have already applied for this job. We will be in touch.' : err.message)
    } finally {
      setBusy(false)
    }
  }

  if (job.loading) return <Spinner label="Loading job" />
  if (job.error) return <ErrorState error={job.error.status === 404 ? { message: 'This job is no longer open.' } : job.error} />

  if (done) {
    return (
      <div role="status" className="flex w-full max-w-lg flex-col items-center gap-3 rounded-lg border border-emerald-200 bg-white p-6 text-center">
        <i className="bi bi-check-circle text-4xl text-emerald-600" aria-hidden="true" />
        <h1 className="text-xl font-semibold text-slate-900">Application received</h1>
        <p className="text-sm text-slate-600">{done.message}</p>
        <p className="text-sm text-slate-600">Your reference: <span className="font-mono font-semibold">{done.reference}</span></p>
        <Link to={`/careers/${company}`} className="text-sm text-indigo-700 hover:underline">See other open positions</Link>
      </div>
    )
  }

  const ready = form.full_name.trim() && form.email.trim() && form.phone.trim() && cv.length && consent
  return (
    <form onSubmit={submit} noValidate className="flex w-full max-w-lg flex-col gap-4 rounded-lg border border-slate-200 bg-white p-4 sm:p-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Apply: {job.data.title}</h1>
        <p className="mt-1 text-sm text-slate-500">{job.data.company}</p>
      </div>
      {message && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{message}</p>}
      <FormInput label="Full name" autoComplete="name" required value={form.full_name} onChange={set('full_name')} error={errors.full_name} />
      <FormInput label="Email" type="email" autoComplete="email" required value={form.email} onChange={set('email')} error={errors.email} />
      <FormInput label="Mobile number" type="tel" autoComplete="tel" inputMode="tel" required placeholder="98765 43210" hint="Indian numbers get +91 automatically" value={form.phone} onChange={set('phone')} error={errors.phone} />
      <FileUpload label="CV" accept=".pdf,.docx" maxBytes={MAX_BYTES} files={cv} onChange={setCv} error={errors.cv} hint="PDF or Word (.docx), up to 5 MB" />
      <FormInput label="Referred by (optional)" value={form.referred_by} onChange={set('referred_by')} error={errors.referred_by} />
      <label className="flex items-start gap-2 text-sm text-slate-700">
        <input type="checkbox" className="mt-1" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        <span>
          I agree that {job.data.company} may use my details and CV for this and future hiring, including AI-assisted screening reviewed by a person. I can download or delete my data at any time.
        </span>
      </label>
      {errors.consent_data_use && <p className="text-xs text-red-600">{[].concat(errors.consent_data_use).join(' ')}</p>}
      <Button type="submit" busy={busy} disabled={!ready} className="min-h-11">Submit application</Button>
    </form>
  )
}
