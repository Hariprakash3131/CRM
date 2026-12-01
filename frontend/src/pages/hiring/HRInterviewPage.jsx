import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { getTimeline } from '../../api/candidates.js'
import { getApplication, getHireConfidence, listHRFeedback, saveHRFeedback, shareWithClient } from '../../api/hiring.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import HireConfidenceCard from '../../components/hiring/HireConfidenceCard.jsx'
import Button from '../../components/ui/Button.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import ReasonDialog from '../../components/ui/ReasonDialog.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import TextArea from '../../components/ui/TextArea.jsx'
import Timeline from '../../components/ui/Timeline.jsx'
import { HR_DECISIONS, HR_REASON_MIN, date } from '../../config/hiring.js'

// /app/hr-interview/:applicationId — everything about the candidate in one place, then the
// HR decision (Selected / On hold / Rejected) with a written reason.
export default function HRInterviewPage() {
  const { applicationId } = useParams()
  const { can } = useAuth()
  const { notify } = useToast()
  const app = useAsync(() => getApplication(applicationId), [applicationId])
  const cand = app.data?.candidate
  const timeline = useAsync(() => (cand ? getTimeline(cand, { page_size: 50 }) : Promise.resolve(null)), [cand])
  const hc = useAsync(() => (cand ? getHireConfidence(cand, applicationId) : Promise.resolve(null)), [cand, applicationId])
  const feedback = useAsync(() => listHRFeedback(applicationId), [applicationId])
  const [form, setForm] = useState({ decision: 'selected', reason: '', notes: '' })
  const [busy, setBusy] = useState('')
  const [errors, setErrors] = useState({})
  const [sharing, setSharing] = useState(false)

  const refreshHc = async () => {
    setBusy('hc')
    try {
      await getHireConfidence(cand, applicationId, true)
      hc.reload()
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }
  const decide = async () => {
    setBusy('decide')
    setErrors({})
    try {
      await saveHRFeedback({ application: Number(applicationId), decision: form.decision, reason: form.reason.trim(), notes: form.notes })
      notify('Decision saved')
      setForm({ decision: 'selected', reason: '', notes: '' })
      app.reload()
      feedback.reload()
      timeline.reload()
    } catch (err) {
      setErrors(err.fields || {})
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }
  const share = async (note) => {
    setBusy('share')
    try {
      await shareWithClient(applicationId, note)
      notify('Shared with the client')
      setSharing(false)
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  if (app.loading) return <Spinner label="Loading candidate" />
  if (app.error) return <ErrorState error={app.error} onRetry={app.reload} />
  const a = app.data
  const reasonShort = form.reason.trim().length < HR_REASON_MIN

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={`HR interview: ${a.candidate_name}`}
        subtitle={<span className="flex flex-wrap items-center gap-2">{a.job_title} <StatusBadge status={a.status} /> <Link to={`/app/candidates/${a.candidate}`} className="text-indigo-700 hover:underline">Profile</Link></span>}
        actions={<>
          {can('candidates.update') && <Button variant="secondary" icon="bi-share" onClick={() => setSharing(true)}>Share with client</Button>}
          {a.status === 'selected' && can('offers.create') && <Link to={`/app/offers/new?application=${a.id}`} className="inline-flex min-h-10 items-center gap-2 rounded-md bg-indigo-600 px-4 text-sm font-medium text-white"><i className="bi bi-file-earmark-text" aria-hidden="true" />Make offer</Link>}
          {['offer_accepted', 'joined'].includes(a.status) && can('onboarding.read') && <Link to={`/app/onboarding/${a.id}`} className="inline-flex min-h-10 items-center rounded-md border border-slate-300 px-4 text-sm">Onboarding</Link>}
        </>}
      />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="flex flex-col gap-4 lg:col-span-2">
          {hc.loading && <Spinner label="Preparing Hire Confidence" />}
          {hc.error && <ErrorState error={hc.error} onRetry={hc.reload} />}
          {hc.data && <HireConfidenceCard report={hc.data} refreshing={busy === 'hc'} onRefresh={refreshHc} />}

          {can('interviews.approve') && (
            <section className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
              <h2 className="font-semibold text-slate-900">HR decision</h2>
              <Select label="Decision" options={HR_DECISIONS} value={form.decision} onChange={(e) => setForm((f) => ({ ...f, decision: e.target.value }))} error={errors.decision} />
              <TextArea label={`Reason (required, at least ${HR_REASON_MIN} characters)`} rows={3} value={form.reason}
                onChange={(e) => setForm((f) => ({ ...f, reason: e.target.value }))} error={errors.reason} />
              <TextArea label="Interview notes (optional)" rows={3} value={form.notes} onChange={(e) => setForm((f) => ({ ...f, notes: e.target.value }))} />
              {errors.non_field_errors && <p role="alert" className="text-sm text-red-700">{[].concat(errors.non_field_errors).join(' ')}</p>}
              <Button className="self-start" variant={form.decision === 'rejected' ? 'danger' : 'primary'} busy={busy === 'decide'} disabled={reasonShort} onClick={decide}>
                Save decision
              </Button>
            </section>
          )}

          <section className="rounded-lg border border-slate-200 bg-white p-4">
            <h2 className="mb-3 font-semibold text-slate-900">Earlier HR decisions</h2>
            {feedback.data?.results.length === 0 && <p className="text-sm text-slate-500">None yet.</p>}
            <ul className="flex flex-col gap-2">
              {feedback.data?.results.map((f) => (
                <li key={f.id} className="rounded-md bg-slate-50 p-3 text-sm">
                  <p className="flex flex-wrap items-center gap-2"><StatusBadge status={f.decision} /> <span className="text-xs text-slate-500">{date(f.created_at)}</span></p>
                  <p className="mt-1 text-slate-800">{f.reason}</p>
                  {f.notes && <p className="mt-1 text-slate-600">{f.notes}</p>}
                </li>
              ))}
            </ul>
          </section>
        </div>
        <section className="rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="mb-3 font-semibold text-slate-900">Full history</h2>
          {timeline.loading && <Spinner label="Loading history" />}
          {timeline.error && <ErrorState error={timeline.error} onRetry={timeline.reload} />}
          {timeline.data && <Timeline events={timeline.data.results} />}
        </section>
      </div>
      {sharing && (
        <ReasonDialog open title="Share with the client" text="The client sees the profile without contact details or salary." confirmLabel="Share"
          busy={busy === 'share'} onConfirm={share} onClose={() => setSharing(false)} />
      )}
    </div>
  )
}
