import { useState } from 'react'
import { listAuditLogs } from '../api/platform.js'
import useAsync from '../hooks/useAsync.js'
import DataTable from '../components/ui/DataTable.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import ErrorState from '../components/ui/ErrorState.jsx'
import FormInput from '../components/ui/FormInput.jsx'
import PageHeader from '../components/ui/PageHeader.jsx'
import Pagination from '../components/ui/Pagination.jsx'
import Spinner from '../components/ui/Spinner.jsx'

// Every recording view, override, decision, export and deletion (rule 7), read-only.
export default function AuditLogPage() {
  const [page, setPage] = useState(1)
  const [filters, setFilters] = useState({ action: '', date_from: '', date_to: '' })
  const params = Object.fromEntries(Object.entries({ ...filters, page }).filter(([, v]) => v))
  const { data, loading, error, reload } = useAsync(() => listAuditLogs(params), [page, filters])
  const set = (key) => (e) => {
    setPage(1)
    setFilters((f) => ({ ...f, [key]: e.target.value }))
  }
  const columns = [
    { key: 'action', label: 'Action', primary: true },
    { key: 'actor_name', label: 'By', render: (r) => r.actor_name || r.actor_type },
    { key: 'object_type', label: 'Object', render: (r) => (r.object_type ? `${r.object_type} #${r.object_id}` : '–') },
    { key: 'reason', label: 'Reason', render: (r) => r.reason || '–' },
    { key: 'created_at', label: 'When', render: (r) => new Date(r.created_at).toLocaleString() },
  ]
  return (
    <>
      <PageHeader title="Audit log" subtitle="Who did what and when" />
      <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <FormInput label="Action" placeholder="e.g. screening.override" value={filters.action} onChange={set('action')} />
        <FormInput label="From" type="date" value={filters.date_from} onChange={set('date_from')} />
        <FormInput label="To" type="date" value={filters.date_to} onChange={set('date_to')} />
      </div>
      {loading && <Spinner />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-journal-text" title="No audit entries" />}
      {data && data.results.length > 0 && <DataTable columns={columns} rows={data.results} />}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}
    </>
  )
}
