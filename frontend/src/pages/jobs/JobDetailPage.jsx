import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  approveJob, closeJob, getJob, holdJob, listApplications, rejectJob, reopenJob, submitJob,
} from '../../api/jobs.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import CloseJobDialog from '../../components/jobs/CloseJobDialog.jsx'
import Button from '../../components/ui/Button.jsx'
import ConfirmDialog from '../../components/ui/ConfirmDialog.jsx'
import DataTable from '../../components/ui/DataTable.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Pagination from '../../components/ui/Pagination.jsx'
import ReasonDialog from '../../components/ui/ReasonDialog.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import {
  JOB_ACTIONS, ROUND_TYPES, WORK_MODES, formatExperience, formatSalary,
} from '../../config/jobs.js'

const date = (v) => (v ? new Date(v).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : '–')

function Fact({ label, children }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="text-sm break-words text-slate-800">{children}</dd>
    </div>
  )
}

function Applications({ jobId }) {
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const { data, loading, error, reload } = useAsync(() => listApplications({ job: jobId, page }), [jobId, page])
  const columns = [
    { key: 'candidate_name', label: 'Candidate', primary: true },
    { key: 'status', label: 'Status', render: (a) => <StatusBadge status={a.status} /> },
    { key: 'source_code', label: 'Source', render: (a) => a.source_code || '–' },
    { key: 'duplicate_match', label: 'Duplicate', render: (a) => (a.duplicate_match ? a.duplicate_match.replace(/_/g, ' ') : '–') },
    { key: 'applied_at', label: 'Applied', render: (a) => date(a.applied_at) },
  ]
  return (
    <section className="mt-6">
      <h2 className="mb-3 font-semibold text-slate-900">Applications {data && <span className="text-slate-500">({data.count})</span>}</h2>
      {loading && <Spinner label="Loading applications" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-person-lines-fill" title="No applications yet" />}
      {data && data.results.length > 0 && <DataTable columns={columns} rows={data.results} onRowClick={(a) => navigate(`/app/candidates/${a.candidate}`)} />}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}
    </section>
  )
}

export default function JobDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { can } = useAuth()
  const { notify } = useToast()
  const { data: job, loading, error, reload } = useAsync(() => getJob(id), [id])
  const [dialog, setDialog] = useState(null)
  const [busy, setBusy] = useState(false)
  const [problems, setProblems] = useState(null)

  const run = async (fn, okText) => {
    setBusy(true)
    setProblems(null)
    try {
      await fn()
      notify(okText)
      setDialog(null)
      reload()
    } catch (err) {
      if (err.fields) setProblems(err.fields)
      notify(err.message, 'error')
      setDialog(null)
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <Spinner label="Loading job" />
  if (error) return <ErrorState error={error} onRetry={reload} />

  const allowed = (JOB_ACTIONS[job.status] || []).filter(([, perm]) => can(perm)).map(([action]) => action)
  const has = (a) => allowed.includes(a)
  const roundLabel = (t) => ROUND_TYPES.find((r) => r.value === t)?.label || t

  return (
    <>
      <PageHeader
        title={job.title}
        subtitle={<span className="flex flex-wrap items-center gap-2"><StatusBadge status={job.status} /> Owner: {job.owner_name}</span>}
        actions={
          <>
            {has('edit') && <Button variant="secondary" icon="bi-pencil" onClick={() => navigate(`/app/jobs/${job.id}/edit`)}>Edit</Button>}
            {has('board') && <Button variant="secondary" icon="bi-kanban" onClick={() => navigate(`/app/jobs/${job.id}/board`)}>Board</Button>}
            {has('bulk') && <Button variant="secondary" icon="bi-upload" onClick={() => navigate(`/app/jobs/${job.id}/bulk-upload`)}>Bulk CV upload</Button>}
            {has('submit') && <Button icon="bi-send" busy={busy} onClick={() => run(() => submitJob(job.id), 'Sent for approval')}>Send for approval</Button>}
            {has('approve') && <Button icon="bi-check-lg" onClick={() => setDialog('approve')}>Approve</Button>}
            {has('reject') && <Button variant="secondary" onClick={() => setDialog('reject')}>Reject</Button>}
            {has('hold') && <Button variant="secondary" icon="bi-pause" onClick={() => setDialog('hold')}>Put on hold</Button>}
            {has('reopen') && <Button icon="bi-play" busy={busy} onClick={() => run(() => reopenJob(job.id), 'Job reopened')}>Reopen</Button>}
            {has('close') && <Button variant="danger" onClick={() => setDialog('close')}>Close</Button>}
          </>
        }
      />
      {problems && (
        <div role="alert" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          <p className="font-medium">Complete these before sending for approval:</p>
          <ul className="mt-1 list-disc pl-5">
            {Object.entries(problems).map(([k, v]) => <li key={k}>{[].concat(v).join(' ')}</li>)}
          </ul>
        </div>
      )}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <section className="rounded-lg border border-slate-200 bg-white p-4 lg:col-span-2">
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <Fact label="Location">{job.location || '–'}</Fact>
            <Fact label="Work mode">{WORK_MODES.find((m) => m.value === job.work_mode)?.label}</Fact>
            <Fact label="Openings">{job.openings}</Fact>
            <Fact label="Experience">{formatExperience(job.min_exp_months, job.max_exp_months)}</Fact>
            <Fact label="Salary (CTC)">{formatSalary(job.salary_min, job.salary_max)}</Fact>
            <Fact label="Qualification">{job.qualification || '–'}</Fact>
            <Fact label="Blind screening">{job.blind_mode ? 'On' : 'Off'}</Fact>
            <Fact label="Published">{date(job.published_at)}</Fact>
            <Fact label="Created">{date(job.created_at)}</Fact>
          </dl>
          <h2 className="mt-4 mb-1 text-sm font-semibold text-slate-900">Skills</h2>
          <div className="flex flex-wrap gap-2">
            {(job.skills || []).map((s) => (
              <span key={s.name} className={`rounded-full px-3 py-1 text-xs ${s.required ? 'bg-indigo-100 text-indigo-800' : 'bg-slate-100 text-slate-600'}`}>
                {s.name}{s.required ? '' : ' (nice)'}
              </span>
            ))}
            {!job.skills?.length && <span className="text-sm text-slate-500">None yet</span>}
          </div>
          <h2 className="mt-4 mb-1 text-sm font-semibold text-slate-900">Description</h2>
          <p className="text-sm whitespace-pre-line text-slate-700">{job.description || 'No description yet.'}</p>
        </section>
        <aside className="flex flex-col gap-4">
          <section className="rounded-lg border border-slate-200 bg-white p-4">
            <h2 className="mb-2 text-sm font-semibold text-slate-900">Hiring rounds</h2>
            {job.rounds?.length ? (
              <ol className="flex flex-col gap-1 text-sm">
                {job.rounds.map((r) => (
                  <li key={r.round_type} className="flex justify-between gap-2">
                    <span>{r.order}. {roundLabel(r.round_type)}</span>
                    <span className="text-slate-500">{r.pass_mark != null ? `${r.pass_mark}%` : '–'}</span>
                  </li>
                ))}
              </ol>
            ) : <p className="text-sm text-slate-500">No rounds set.</p>}
          </section>
          {job.career_url && job.status === 'open' && (
            <section className="rounded-lg border border-slate-200 bg-white p-4 text-sm">
              <h2 className="mb-1 font-semibold text-slate-900">Career page</h2>
              <Link to={new URL(job.career_url, window.location.origin).pathname} className="break-all text-indigo-700 hover:underline">{job.career_url}</Link>
            </section>
          )}
          {job.close_reason && <p className="text-sm text-slate-600">Closed: {job.close_reason}</p>}
        </aside>
      </div>
      {can('candidates.read') && <Applications jobId={job.id} />}

      <ConfirmDialog
        open={dialog === 'approve'}
        title="Approve and publish?"
        text="The job opens and appears on the career page."
        confirmLabel="Approve"
        busy={busy}
        onConfirm={() => run(() => approveJob(job.id), 'Job approved and published')}
        onClose={() => setDialog(null)}
      />
      {dialog === 'reject' && (
        <ReasonDialog open title="Reject this job?" confirmLabel="Reject" busy={busy}
          onConfirm={(c) => run(() => rejectJob(job.id, c), 'Job sent back to draft')} onClose={() => setDialog(null)} />
      )}
      {dialog === 'hold' && (
        <ReasonDialog open title="Put job on hold?" text="It leaves the career page until reopened." confirmLabel="Put on hold" busy={busy}
          onConfirm={(r) => run(() => holdJob(job.id, r), 'Job on hold')} onClose={() => setDialog(null)} />
      )}
      {dialog === 'close' && (
        <CloseJobDialog job={job} busy={busy} onClose={() => setDialog(null)}
          onConfirm={(reason, note) => run(() => closeJob(job.id, reason, note), 'Job closed')} />
      )}
    </>
  )
}
