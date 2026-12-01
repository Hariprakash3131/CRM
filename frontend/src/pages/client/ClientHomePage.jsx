import { useState } from 'react'
import { Link } from 'react-router-dom'
import { clientDecideJob, clientJobs } from '../../api/hiring.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Button from '../../components/ui/Button.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import ReasonDialog from '../../components/ui/ReasonDialog.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'

const card = 'flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-300'

// /client — the client's jobs (approve or send back) and links to the rest of the portal.
export default function ClientHomePage() {
  const { user, can } = useAuth()
  const { notify } = useToast()
  const { data, loading, error, reload } = useAsync(() => clientJobs({ page_size: 50 }), [])
  const [sendBack, setSendBack] = useState(null)
  const [busy, setBusy] = useState('')

  const decide = async (job, approve, comment = '') => {
    setBusy(`${job.id}`)
    try {
      await clientDecideJob(job.id, approve, comment)
      notify(approve ? 'Job approved' : 'Job sent back to the agency')
      setSendBack(null)
      reload()
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  return (
    <>
      <PageHeader title={`Hello, ${user?.full_name || ''}`} subtitle={`${user?.company?.name} client portal`} />
      <div className="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Link to="/client/candidates" className={card}><i className="bi bi-people text-xl text-indigo-600" aria-hidden="true" /><span className="font-medium">Shared candidates</span></Link>
        <Link to="/client/offers" className={card}><i className="bi bi-file-earmark-check text-xl text-indigo-600" aria-hidden="true" /><span className="font-medium">Offers and joinings</span></Link>
        <Link to="/client/job-requests" className={card}><i className="bi bi-plus-square text-xl text-indigo-600" aria-hidden="true" /><span className="font-medium">Job requests</span></Link>
      </div>
      <h2 className="mb-3 font-semibold text-slate-900">My jobs</h2>
      {loading && <Spinner label="Loading jobs" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-briefcase" title="No jobs yet" text="Ask the agency for a new job from Job requests." />}
      <ul className="flex flex-col gap-3">
        {data?.results.map((j) => (
          <li key={j.id} className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="font-medium text-slate-900">{j.title}</p>
              <p className="flex flex-wrap items-center gap-2 text-sm text-slate-600"><StatusBadge status={j.status} />{j.openings} opening{j.openings === 1 ? '' : 's'} · {j.application_count} applications</p>
            </div>
            {j.status === 'pending_approval' && can('jobs.approve') && (
              <div className="flex gap-2">
                <Button variant="secondary" onClick={() => setSendBack(j)}>Send back</Button>
                <Button icon="bi-check-lg" busy={busy === `${j.id}`} onClick={() => decide(j, true)}>Approve</Button>
              </div>
            )}
          </li>
        ))}
      </ul>
      {sendBack && (
        <ReasonDialog open title={`Send back ${sendBack.title}?`} text="The agency sees your comment and edits the job." confirmLabel="Send back"
          busy={busy === `${sendBack.id}`} onConfirm={(c) => decide(sendBack, false, c)} onClose={() => setSendBack(null)} />
      )}
    </>
  )
}
