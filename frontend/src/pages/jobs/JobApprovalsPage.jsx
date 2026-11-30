import { useState } from 'react'
import { Link } from 'react-router-dom'
import { approveJob, listJobs, rejectJob } from '../../api/jobs.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Button from '../../components/ui/Button.jsx'
import ConfirmDialog from '../../components/ui/ConfirmDialog.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Pagination from '../../components/ui/Pagination.jsx'
import ReasonDialog from '../../components/ui/ReasonDialog.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { formatExperience, formatSalary } from '../../config/jobs.js'

export default function JobApprovalsPage() {
  const { notify } = useToast()
  const [page, setPage] = useState(1)
  const { data, loading, error, reload } = useAsync(() => listJobs({ status: 'pending_approval', page }), [page])
  const [approving, setApproving] = useState(null)
  const [rejecting, setRejecting] = useState(null)
  const [busy, setBusy] = useState(false)
  const [reasonError, setReasonError] = useState(null)

  const run = async (fn, okText, close) => {
    setBusy(true)
    try {
      await fn()
      notify(okText)
      close()
      reload()
    } catch (err) {
      setReasonError(err.fields?.comment)
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader title="Job approvals" subtitle="Requisitions waiting for your decision" />
      {loading && <Spinner label="Loading approvals" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-check2-all" title="Nothing to approve" text="New requisitions sent for approval appear here." />}
      {data && data.results.length > 0 && (
        <ul className="flex flex-col gap-3">
          {data.results.map((job) => (
            <li key={job.id} className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <Link to={`/app/jobs/${job.id}`} className="font-medium text-indigo-700 hover:underline">{job.title}</Link>
                <p className="mt-1 text-sm break-words text-slate-600">
                  {job.owner_name} · {job.openings} opening{job.openings === 1 ? '' : 's'} · {formatExperience(job.min_exp_months, job.max_exp_months)} · {formatSalary(job.salary_min, job.salary_max)}
                </p>
                <p className="mt-1 text-xs text-slate-500">{(job.skills || []).map((s) => s.name).join(', ')}</p>
              </div>
              <div className="flex shrink-0 gap-2">
                <Button variant="secondary" icon="bi-x-lg" onClick={() => { setReasonError(null); setRejecting(job) }}>Reject</Button>
                <Button icon="bi-check-lg" onClick={() => setApproving(job)}>Approve</Button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}

      <ConfirmDialog
        open={Boolean(approving)}
        title="Approve and publish?"
        text={`${approving?.title} will open and appear on the career page.`}
        confirmLabel="Approve"
        busy={busy}
        onConfirm={() => run(() => approveJob(approving.id), 'Job approved and published', () => setApproving(null))}
        onClose={() => setApproving(null)}
      />
      {rejecting && (
        <ReasonDialog
          open
          title={`Reject ${rejecting.title}?`}
          text="The job goes back to draft and the owner sees your reason."
          confirmLabel="Reject"
          busy={busy}
          error={reasonError}
          onConfirm={(comment) => run(() => rejectJob(rejecting.id, comment), 'Job sent back to draft', () => setRejecting(null))}
          onClose={() => setRejecting(null)}
        />
      )}
    </>
  )
}
