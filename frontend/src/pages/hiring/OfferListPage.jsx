import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listOffers } from '../../api/hiring.js'
import useAsync from '../../hooks/useAsync.js'
import DataTable from '../../components/ui/DataTable.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Pagination from '../../components/ui/Pagination.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import { OFFER_STATUSES, date, lakh } from '../../config/hiring.js'

// /app/offers — every offer with its stage. New offers start from the HR interview page.
export default function OfferListPage() {
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const [status, setStatus] = useState('')
  const { data, loading, error, reload } = useAsync(() => listOffers({ page, status: status || undefined }), [page, status])
  const columns = [
    { key: 'candidate_name', label: 'Candidate', primary: true },
    { key: 'designation', label: 'Designation' },
    { key: 'ctc', label: 'CTC', render: (o) => lakh(o.ctc) },
    { key: 'status', label: 'Status', render: (o) => <StatusBadge status={o.status} /> },
    { key: 'joining_date', label: 'Joining', render: (o) => date(o.joining_date) },
    { key: 'valid_until', label: 'Valid until', render: (o) => date(o.valid_until) },
  ]
  return (
    <>
      <PageHeader title="Offers" subtitle="Draft → HR Manager approval → sent → accepted with an email code" />
      <div className="mb-4 max-w-xs">
        <Select aria-label="Offer status" options={OFFER_STATUSES} value={status} onChange={(e) => { setPage(1); setStatus(e.target.value) }} />
      </div>
      {loading && <Spinner label="Loading offers" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-file-earmark-text" title="No offers" text="Make an offer from the HR interview page after selecting a candidate." />}
      {data && data.results.length > 0 && <DataTable columns={columns} rows={data.results} onRowClick={(o) => navigate(`/app/offers/${o.id}`)} />}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}
    </>
  )
}
