import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listRound2 } from '../../api/round2.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import AssignDialog from '../../components/round2/AssignDialog.jsx'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import DataTable from '../../components/ui/DataTable.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Pagination from '../../components/ui/Pagination.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { statusLabel } from '../../components/ui/StatusBadge.jsx'
import { REVIEW_STATUSES } from '../../config/round2.js'

const REVIEW_TONE = { pending: 'amber', pass: 'green', fail: 'red', not_required: 'gray' }

// /app/round2 — Round 2 attempts with score, pass and review status.
export default function Round2ListPage() {
  const { can } = useAuth()
  const { notify } = useToast()
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const [review, setReview] = useState('')
  const [assigning, setAssigning] = useState(false)
  const { data, loading, error, reload } = useAsync(() => listRound2({ page, review_status: review || undefined }), [page, review])
  const columns = [
    { key: 'candidate_name', label: 'Candidate', primary: true },
    { key: 'title', label: 'Assessment' },
    { key: 'status', label: 'Status', render: (a) => statusLabel(a.status) },
    { key: 'percent', label: 'Score', render: (a) => (a.percent == null ? '–' : `${Math.round(Number(a.percent))}%`) },
    { key: 'passed', label: 'Result', render: (a) => (a.passed == null ? '–' : a.passed ? 'Pass' : 'Fail') },
    { key: 'review_status', label: 'Review', render: (a) => <Badge tone={REVIEW_TONE[a.review_status]}>{statusLabel(a.review_status)}</Badge> },
  ]
  return (
    <>
      <PageHeader title="Round 2 results" subtitle="Scores from test cases and AI evaluation; flagged tests need a person's decision"
        actions={can('interviews.create') && <Button icon="bi-send" onClick={() => setAssigning(true)}>Assign test</Button>} />
      <div className="mb-4 max-w-xs">
        <Select aria-label="Review status" options={REVIEW_STATUSES} value={review} onChange={(e) => { setPage(1); setReview(e.target.value) }} />
      </div>
      {loading && <Spinner label="Loading Round 2 results" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-code-square" title="No Round 2 tests yet" />}
      {data && data.results.length > 0 && <DataTable columns={columns} rows={data.results} onRowClick={(a) => navigate(`/app/round2/${a.id}/report`)} />}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}
      {assigning && <AssignDialog onClose={() => setAssigning(false)} onAssigned={() => { setAssigning(false); notify('Round 2 test assigned; the candidate gets an email'); reload() }} />}
    </>
  )
}
