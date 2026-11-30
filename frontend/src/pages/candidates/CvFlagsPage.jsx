import { useState } from 'react'
import { Link } from 'react-router-dom'
import { listCvFlags, reviewCvFlag } from '../../api/candidates.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Pagination from '../../components/ui/Pagination.jsx'
import ReasonDialog from '../../components/ui/ReasonDialog.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { CV_FLAG_KINDS, CV_FLAG_STATUSES, shortDate } from '../../config/candidates.js'

const FLAG_TONE = { open: 'amber', confirmed: 'red', dismissed: 'gray' }

// Detail is free-form JSON from the checker; show its values as short lines.
function Detail({ detail }) {
  const entries = Object.entries(detail || {})
  if (!entries.length) return null
  return (
    <ul className="mt-2 flex flex-col gap-0.5 text-xs text-slate-600">
      {entries.map(([k, v]) => (
        <li key={k} className="break-words"><span className="font-medium">{k.replace(/_/g, ' ')}:</span> {typeof v === 'object' ? JSON.stringify(v) : String(v)}</li>
      ))}
    </ul>
  )
}

// A flag is a hint, not a verdict: a person confirms or dismisses it with a reason.
export default function CvFlagsPage() {
  const { notify } = useToast()
  const [page, setPage] = useState(1)
  const [status, setStatus] = useState('open')
  const { data, loading, error, reload } = useAsync(() => listCvFlags({ page, status: status || undefined }), [page, status])
  const [reviewing, setReviewing] = useState(null) // { flag, decision }
  const [busy, setBusy] = useState(false)

  const review = async (reason) => {
    setBusy(true)
    try {
      await reviewCvFlag(reviewing.flag.id, reviewing.decision, reason)
      notify(reviewing.decision === 'confirmed' ? 'Flag confirmed' : 'Flag dismissed')
      setReviewing(null)
      reload()
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader title="CV checks" subtitle="CVs the system thinks may be copied or have impossible dates. Review each one." />
      <div className="mb-4 max-w-xs">
        <Select aria-label="Flag status" options={CV_FLAG_STATUSES} value={status} onChange={(e) => { setPage(1); setStatus(e.target.value) }} />
      </div>
      {loading && <Spinner label="Loading flags" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-shield-check" title="No flags to review" />}
      {data && data.results.length > 0 && (
        <ul className="flex flex-col gap-3">
          {data.results.map((f) => (
            <li key={f.id} className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:flex-row sm:items-start sm:justify-between">
              <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-slate-900">{CV_FLAG_KINDS[f.kind] || f.kind}</span>
                  <Badge tone={FLAG_TONE[f.status]}>{f.status}</Badge>
                </p>
                <p className="mt-1 text-sm text-slate-600">
                  <Link to={`/app/candidates/${f.candidate}`} className="text-indigo-700 hover:underline">Candidate #{f.candidate}</Link> · {shortDate(f.created_at)}
                </p>
                <Detail detail={f.detail} />
                {f.review_reason && <p className="mt-2 text-sm text-slate-700">{f.reviewed_by_name}: {f.review_reason}</p>}
              </div>
              {f.status === 'open' && (
                <div className="flex shrink-0 gap-2">
                  <Button variant="secondary" onClick={() => setReviewing({ flag: f, decision: 'dismissed' })}>Dismiss</Button>
                  <Button variant="danger" onClick={() => setReviewing({ flag: f, decision: 'confirmed' })}>Confirm</Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}
      {reviewing && (
        <ReasonDialog
          open
          title={reviewing.decision === 'confirmed' ? 'Confirm: fake or copied CV' : 'Dismiss this flag'}
          text={reviewing.decision === 'confirmed' ? 'This marks the CV as fake or copied. It does not reject the candidate by itself.' : 'The CV looks genuine after your check.'}
          confirmLabel={reviewing.decision === 'confirmed' ? 'Confirm flag' : 'Dismiss flag'}
          busy={busy}
          onConfirm={review}
          onClose={() => setReviewing(null)}
        />
      )}
    </>
  )
}
