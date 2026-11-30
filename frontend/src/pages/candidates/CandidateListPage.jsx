import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listCandidates } from '../../api/candidates.js'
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
import { statusLabel } from '../../components/ui/StatusBadge.jsx'
import { CANDIDATE_STATUSES, MAX_COMPARE, years } from '../../config/candidates.js'

const STATUS_OPTIONS = [{ value: '', label: 'Any status' }, ...CANDIDATE_STATUSES.map((s) => ({ value: s, label: statusLabel(s) }))]
const EXP_OPTIONS = [
  { value: '', label: 'Any experience' },
  { value: '12', label: '1+ years' },
  { value: '36', label: '3+ years' },
  { value: '60', label: '5+ years' },
  { value: '120', label: '10+ years' },
]

export default function CandidateListPage() {
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const [filters, setFilters] = useState({ search: '', skill: '', status: '', min_exp_months: '' })
  const [picked, setPicked] = useState([])
  const { data, loading, error, reload } = useAsync(
    () => listCandidates({
      page,
      search: filters.search || undefined,
      skill: filters.skill || undefined,
      status: filters.status || undefined,
      min_exp_months: filters.min_exp_months || undefined,
    }),
    [page, filters],
  )
  const setFilter = (key) => (e) => {
    setPage(1)
    setFilters((f) => ({ ...f, [key]: e.target.value }))
  }
  const toggle = (id) =>
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < MAX_COMPARE ? [...p, id] : p))

  const columns = [
    {
      key: 'pick',
      label: 'Compare',
      render: (c) => (
        <input
          type="checkbox"
          aria-label={`Compare ${c.full_name}`}
          checked={picked.includes(c.id)}
          disabled={!picked.includes(c.id) && picked.length >= MAX_COMPARE}
          onClick={(e) => e.stopPropagation()}
          onChange={() => toggle(c.id)}
          className="h-5 w-5"
        />
      ),
    },
    {
      key: 'full_name',
      label: 'Candidate',
      primary: true,
      render: (c) => (
        <span className="inline-flex items-center gap-1.5">
          {c.blind && <i className="bi bi-eye-slash text-slate-400" title="Identity hidden (blind screening)" aria-label="Identity hidden" />}
          {c.full_name}
        </span>
      ),
    },
    { key: 'current_title', label: 'Title', render: (c) => c.current_title || '–' },
    { key: 'total_exp_months', label: 'Experience', render: (c) => years(c.total_exp_months) },
    { key: 'location', label: 'Location', render: (c) => c.location || '–' },
    { key: 'skills', label: 'Skills', render: (c) => (c.skills || []).slice(0, 4).join(', ') || '–' },
    { key: 'source_code', label: 'Source', render: (c) => c.source_code || '–' },
  ]

  return (
    <>
      <PageHeader
        title="Candidates"
        subtitle="Everyone who applied or was uploaded. Names stay hidden for blind-screened jobs until shortlisting."
        actions={
          <>
            <Button variant="secondary" icon="bi-collection" onClick={() => navigate('/app/talent-pool')}>Talent pool</Button>
            <Button icon="bi-layout-three-columns" disabled={picked.length < 2} onClick={() => navigate(`/app/candidates/compare?ids=${picked.join(',')}`)}>
              Compare {picked.length ? `(${picked.length})` : ''}
            </Button>
          </>
        }
      />
      <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <FormInput aria-label="Search candidates" placeholder="Name or title" value={filters.search} onChange={setFilter('search')} />
        <FormInput aria-label="Skill" placeholder="Skill, e.g. python" value={filters.skill} onChange={setFilter('skill')} />
        <Select aria-label="Application status" options={STATUS_OPTIONS} value={filters.status} onChange={setFilter('status')} />
        <Select aria-label="Experience" options={EXP_OPTIONS} value={filters.min_exp_months} onChange={setFilter('min_exp_months')} />
      </div>
      {picked.length > 0 && (
        <p className="mb-3 text-sm text-slate-600">
          {picked.length} of {MAX_COMPARE} picked for comparison.{' '}
          <button type="button" className="text-indigo-700 underline" onClick={() => setPicked([])}>Clear</button>
        </p>
      )}
      {loading && <Spinner label="Loading candidates" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-people" title="No candidates match" text="Try fewer filters." />}
      {data && data.results.length > 0 && (
        <DataTable columns={columns} rows={data.results} onRowClick={(c) => navigate(`/app/candidates/${c.id}`)} />
      )}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}
    </>
  )
}
