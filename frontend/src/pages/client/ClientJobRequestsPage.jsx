import { useState } from 'react'
import { clientJobRequests, createJobRequest } from '../../api/hiring.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Button from '../../components/ui/Button.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import TagInput from '../../components/ui/TagInput.jsx'
import TextArea from '../../components/ui/TextArea.jsx'
import { date, lakh } from '../../config/hiring.js'

const EMPTY = { title: '', description: '', skills: [], openings: '1', budget_min: '', budget_max: '' }

// /client/job-requests — ask the agency for a new job; the agency turns it into a job.
export default function ClientJobRequestsPage() {
  const { can } = useAuth()
  const { notify } = useToast()
  const { data, loading, error, reload } = useAsync(() => clientJobRequests({ page_size: 50 }), [])
  const [f, setF] = useState(EMPTY)
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e?.target ? e.target.value : e }))

  const send = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErrors({})
    try {
      await createJobRequest({
        title: f.title.trim(), description: f.description, skills: f.skills.map((s) => s.name), openings: Number(f.openings),
        budget_min: f.budget_min ? Number(f.budget_min) : null, budget_max: f.budget_max ? Number(f.budget_max) : null,
      })
      notify('Request sent to the agency')
      setF(EMPTY)
      reload()
    } catch (err) {
      setErrors(err.fields || {})
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Job requests" subtitle="Tell the agency what you need; they turn it into a job for your approval" />
      {can('jobs.approve') && (
        <form onSubmit={send} noValidate className="grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-2">
          <FormInput label="Job title" value={f.title} onChange={set('title')} error={errors.title} className="sm:col-span-2" />
          <TextArea label="What the person will do" rows={4} value={f.description} onChange={set('description')} error={errors.description} className="sm:col-span-2" />
          <div className="sm:col-span-2"><TagInput label="Skills" value={f.skills} onChange={set('skills')} withRequired={false} error={errors.skills} /></div>
          <FormInput label="Openings" type="number" min="1" value={f.openings} onChange={set('openings')} error={errors.openings} />
          <div className="grid grid-cols-2 gap-3">
            <FormInput label="Budget from (₹/yr)" type="number" min="0" value={f.budget_min} onChange={set('budget_min')} error={errors.budget_min} />
            <FormInput label="Budget to (₹/yr)" type="number" min="0" value={f.budget_max} onChange={set('budget_max')} error={errors.budget_max} />
          </div>
          <Button type="submit" className="self-start" busy={busy} disabled={!f.title.trim() || !f.description.trim()}>Send request</Button>
        </form>
      )}
      <section>
        <h2 className="mb-3 font-semibold text-slate-900">My requests</h2>
        {loading && <Spinner label="Loading requests" />}
        {error && <ErrorState error={error} onRetry={reload} />}
        {data && data.results.length === 0 && <EmptyState icon="bi-inbox" title="No requests yet" />}
        <ul className="flex flex-col gap-2">
          {data?.results.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white p-3 text-sm">
              <span><span className="font-medium text-slate-900">{r.title}</span> · {r.openings} opening{r.openings === 1 ? '' : 's'}{r.budget_max ? ` · up to ${lakh(r.budget_max)}` : ''} · {date(r.created_at)}</span>
              <StatusBadge status={r.status} />
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
