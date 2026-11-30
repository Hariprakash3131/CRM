import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listAttempts, listReviewQueue } from '../../api/aptitude.js'
import useAsync from '../../hooks/useAsync.js'
import Badge from '../../components/ui/Badge.jsx'
import DataTable from '../../components/ui/DataTable.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Pagination from '../../components/ui/Pagination.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { statusLabel } from '../../components/ui/StatusBadge.jsx'
import { REVIEW_STATUSES } from '../../config/aptitude.js'

const REVIEW_TONE = { pending: 'amber', valid: 'green', malpractice: 'red', not_required: 'gray' }

// Two uses: all attempts (/app/aptitude/attempts) and the review queue (/app/proctoring/review),
// which lists finished attempts with violations waiting for a recruiter, oldest first.
export default function AttemptListPage({ queue = false }) {
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const [review, setReview] = useState('')
  const { data, loading, error, reload } = useAsync(
    () => (queue ? listReviewQueue({ page }) : listAttempts({ page, review_status: review || undefined })),
    [queue, page, review],
  )
  const columns = [
    { key: 'candidate_name', label: 'Candidate', primary: true },
    { key: 'test', label: 'Test' },
    { key: 'status', label: 'Status', render: (a) => statusLabel(a.status) },
    { key: 'percent', label: 'Score', render: (a) => (a.percent == null ? '–' : `${Math.round(a.percent)}%`) },
    { key: 'integrity_score', label: 'Integrity', render: (a) => a.integrity_score ?? '–' },
    { key: 'strikes', label: 'Strikes' },
    { key: 'review_status', label: 'Review', render: (a) => <Badge tone={REVIEW_TONE[a.review_status]}>{statusLabel(a.review_status)}</Badge> },
    { key: 'submitted_at', label: 'Finished', render: (a) => (a.submitted_at ? new Date(a.submitted_at).toLocaleString('en-IN') : '–') },
  ]
  return (
    <>
      <PageHeader
        title={queue ? 'Proctoring review' : 'Test attempts'}
        subtitle={queue ? 'Flagged tests, oldest first. Watch the clips and decide Valid or Malpractice with a reason.' : 'Scores, integrity and review status'}
      />
      {!queue && (
        <div className="mb-4 max-w-xs">
          <Select aria-label="Review status" options={REVIEW_STATUSES} value={review} onChange={(e) => { setPage(1); setReview(e.target.value) }} />
        </div>
      )}
      {loading && <Spinner label="Loading attempts" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && (
        <EmptyState icon="bi-clipboard-check" title={queue ? 'Nothing to review' : 'No attempts yet'} text={queue ? 'Flagged tests appear here when they finish.' : undefined} />
      )}
      {data && data.results.length > 0 && (
        <DataTable columns={columns} rows={data.results} onRowClick={(a) => navigate(`/app/aptitude/attempts/${a.id}`)} />
      )}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}
    </>
  )
}
