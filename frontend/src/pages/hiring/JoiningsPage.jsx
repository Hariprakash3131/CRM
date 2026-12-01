import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listJoinings } from '../../api/hiring.js'
import useAsync from '../../hooks/useAsync.js'
import DataTable from '../../components/ui/DataTable.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Pagination from '../../components/ui/Pagination.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import { date } from '../../config/hiring.js'

// /app/onboarding — accepted offers moving to joining; each opens its checklist.
export default function JoiningsPage() {
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const { data, loading, error, reload } = useAsync(() => listJoinings({ page }), [page])
  const columns = [
    { key: 'candidate_name', label: 'Candidate', primary: true },
    { key: 'joining_date', label: 'Joining date', render: (j) => date(j.joining_date) },
    { key: 'status', label: 'Status', render: (j) => <StatusBadge status={j.status} /> },
    { key: 'joined_on', label: 'Joined on', render: (j) => date(j.joined_on) },
  ]
  return (
    <>
      <PageHeader title="Onboarding" subtitle="Documents and joining for accepted offers" />
      {loading && <Spinner label="Loading joinings" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-person-check" title="Nobody is joining yet" text="Candidates appear here when they accept an offer." />}
      {data && data.results.length > 0 && <DataTable columns={columns} rows={data.results} onRowClick={(j) => navigate(`/app/onboarding/${j.application}`)} />}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}
    </>
  )
}
