import { clientOffers } from '../../api/hiring.js'
import useAsync from '../../hooks/useAsync.js'
import DataTable from '../../components/ui/DataTable.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import { date } from '../../config/hiring.js'

// /client/offers — offers for the client's jobs (salary is not shown to clients).
export default function ClientOffersPage() {
  const { data, loading, error, reload } = useAsync(() => clientOffers({ page_size: 100 }), [])
  const columns = [
    { key: 'candidate_name', label: 'Candidate', primary: true },
    { key: 'job_title', label: 'Job' },
    { key: 'designation', label: 'Designation' },
    { key: 'status', label: 'Status', render: (o) => <StatusBadge status={o.status} /> },
    { key: 'joining_date', label: 'Joining', render: (o) => date(o.joining_date) },
    { key: 'accepted_at', label: 'Accepted', render: (o) => date(o.accepted_at) },
  ]
  return (
    <>
      <PageHeader title="Offers and joinings" subtitle="Offers sent for your jobs" />
      {loading && <Spinner label="Loading offers" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-file-earmark-check" title="No offers yet" />}
      {data && data.results.length > 0 && <DataTable columns={columns} rows={data.results} />}
    </>
  )
}
