import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { documentFile, getApplication, listDocuments, listJoinings, updateJoining, verifyDocument } from '../../api/hiring.js'
import { absoluteUrl } from '../../api/client.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Button from '../../components/ui/Button.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import ReasonDialog from '../../components/ui/ReasonDialog.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import TextArea from '../../components/ui/TextArea.jsx'
import { JOINING_STATUSES, date } from '../../config/hiring.js'

// /app/onboarding/:applicationId — verify documents (reject needs a reason) and confirm joining.
export default function OnboardingPage() {
  const { applicationId } = useParams()
  const { can } = useAuth()
  const { notify } = useToast()
  const app = useAsync(() => getApplication(applicationId), [applicationId])
  const docs = useAsync(() => listDocuments(applicationId), [applicationId])
  const joinings = useAsync(() => listJoinings({ page_size: 100 }), [])
  const joining = joinings.data?.results.find((j) => String(j.application) === String(applicationId))
  const [rejecting, setRejecting] = useState(null)
  const [busy, setBusy] = useState('')
  const [jf, setJf] = useState(null)

  const run = async (name, fn, ok, after) => {
    setBusy(name)
    try {
      const res = await fn()
      notify(ok)
      after?.(res)
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }
  const view = (doc) => run(`view-${doc.id}`, () => documentFile(doc.id), 'Opening the document (audit logged)', (r) => window.open(absoluteUrl(r.url), '_blank', 'noopener'))

  if (app.loading || docs.loading) return <Spinner label="Loading onboarding" />
  if (app.error || docs.error) return <ErrorState error={app.error || docs.error} onRetry={() => { app.reload(); docs.reload() }} />
  const list = docs.data || []
  const done = list.filter((d) => d.status === 'verified').length
  const form = jf || { status: joining?.status || 'pending', joining_date: joining?.joining_date || '', joined_on: joining?.joined_on || '', reason: '' }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader title={`Onboarding: ${app.data.candidate_name}`}
        subtitle={<span className="flex flex-wrap items-center gap-2">{app.data.job_title} <StatusBadge status={app.data.status} /> {done} of {list.length} documents verified <Link to={`/app/hr-interview/${applicationId}`} className="text-indigo-700 hover:underline">HR interview</Link></span>} />
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="mb-3 font-semibold text-slate-900">Documents</h2>
        {list.length === 0 && <EmptyState icon="bi-folder2" title="No checklist yet" text="The checklist starts when the candidate accepts the offer." />}
        <ul className="flex flex-col divide-y divide-slate-100">
          {list.map((d) => (
            <li key={d.id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-2 font-medium text-slate-900">{d.label} <StatusBadge status={d.status} /></p>
                <p className="text-xs text-slate-500">{d.original_name ? `${d.original_name} · uploaded ${date(d.uploaded_at)}` : 'Not uploaded yet'}</p>
                {d.reject_reason && <p className="text-xs text-red-700">Rejected: {d.reject_reason}</p>}
              </div>
              <div className="flex flex-wrap gap-2">
                {d.original_name && <Button variant="secondary" icon="bi-eye" busy={busy === `view-${d.id}`} onClick={() => view(d)}>View</Button>}
                {can('onboarding.approve') && d.status === 'uploaded' && (
                  <>
                    <Button icon="bi-check-lg" busy={busy === `ok-${d.id}`} onClick={() => run(`ok-${d.id}`, () => verifyDocument(d.id, 'verified'), 'Document verified', docs.reload)}>Verify</Button>
                    <Button variant="danger" onClick={() => setRejecting(d)}>Reject</Button>
                  </>
                )}
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="font-semibold text-slate-900">Joining</h2>
        {!joining ? <p className="text-sm text-slate-500">Starts when the offer is accepted.</p> : (
          <fieldset disabled={!can('onboarding.update')} className="grid min-w-0 grid-cols-1 gap-3 sm:grid-cols-2">
            <Select label="Status" options={JOINING_STATUSES} value={form.status} onChange={(e) => setJf({ ...form, status: e.target.value })} />
            <FormInput label="Joining date" type="date" value={form.joining_date || ''} onChange={(e) => setJf({ ...form, joining_date: e.target.value })} />
            {form.status === 'joined' && <FormInput label="Joined on" type="date" value={form.joined_on || ''} onChange={(e) => setJf({ ...form, joined_on: e.target.value })} />}
            {form.status === 'not_joined' && <TextArea label="Reason (required)" rows={2} className="sm:col-span-2" value={form.reason} onChange={(e) => setJf({ ...form, reason: e.target.value })} />}
            {can('onboarding.update') && (
              <Button className="self-end justify-self-start" busy={busy === 'join'} disabled={form.status === 'not_joined' && !form.reason.trim()}
                onClick={() => run('join', () => updateJoining(joining.id, {
                  status: form.status,
                  ...(form.joining_date ? { joining_date: form.joining_date } : {}),
                  ...(form.status === 'joined' && form.joined_on ? { joined_on: form.joined_on } : {}),
                  reason: form.reason,
                }), 'Joining updated', () => { setJf(null); joinings.reload(); app.reload() })}>
                Save joining
              </Button>
            )}
          </fieldset>
        )}
      </section>
      {rejecting && (
        <ReasonDialog open title={`Reject ${rejecting.label}?`} text="The candidate sees the reason and can upload again." confirmLabel="Reject" busy={busy === 'reject'}
          onConfirm={(reason) => run('reject', () => verifyDocument(rejecting.id, 'rejected', reason), 'Document rejected', () => { setRejecting(null); docs.reload() })}
          onClose={() => setRejecting(null)} />
      )}
    </div>
  )
}
