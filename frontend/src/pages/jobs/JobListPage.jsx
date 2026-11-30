import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { listJobs } from '../../api/jobs.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import Button from '../../components/ui/Button.jsx'
import DataTable from '../../components/ui/DataTable.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Pagination from '../../components/ui/Pagination.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import { JOB_STATUSES, WORK_MODES } from '../../config/jobs.js'

export default function JobListPage() {
  const { can } = useAuth()
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const [filters, setFilters] = useState({ search: '', status: '' })
  const { data, loading, error, reload } = useAsync(
    () => listJobs({ page, search: filters.search || undefined, status: filters.status || undefined }),
    [page, filters],
  )
  const setFilter = (key) => (e) => {
    setPage(1)
    setFilters((f) => ({ ...f, [key]: e.target.value }))
  }

  const columns = [
    { key: 'title', label: 'Job', primary: true },
    { key: 'status', label: 'Status', render: (j) => <StatusBadge status={j.status} /> },
    { key: 'location', label: 'Location', render: (j) => `${j.location || '–'} · ${WORK_MODES.find((m) => m.value === j.work_mode)?.label || j.work_mode}` },
    { key: 'openings', label: 'Openings' },
    { key: 'application_count', label: 'Applications' },
    { key: 'owner_name', label: 'Owner' },
  ]

  return (
    <>
      <PageHeader
        title="Jobs"
        subtitle="Requisitions, approvals and job posts"
        actions={
          <>
            {can('jobs.approve') && (
              <Link to="/app/jobs/approvals" className="inline-flex min-h-10 items-center gap-2 rounded-md border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 hover:bg-slate-50">
                <i className="bi bi-check2-square" aria-hidden="true" /> Approvals
              </Link>
            )}
            {can('jobs.create') && (
              <Button icon="bi-plus-lg" onClick={() => navigate('/app/jobs/new')}>New job</Button>
            )}
          </>
        }
      />
      <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <FormInput aria-label="Search jobs" placeholder="Search by title" value={filters.search} onChange={setFilter('search')} className="sm:col-span-2" />
        <Select aria-label="Status" options={JOB_STATUSES} value={filters.status} onChange={setFilter('status')} />
      </div>
      {loading && <Spinner label="Loading jobs" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && (
        <EmptyState icon="bi-briefcase" title="No jobs yet" text={can('jobs.create') ? 'Create the first job requisition.' : 'Jobs you can see will appear here.'} />
      )}
      {data && data.results.length > 0 && (
        <DataTable columns={columns} rows={data.results} onRowClick={(j) => navigate(`/app/jobs/${j.id}`)} />
      )}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}
    </>
  )
}
