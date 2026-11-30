import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { listPublicJobs } from '../../api/jobs.js'
import useAsync from '../../hooks/useAsync.js'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import Pagination from '../../components/ui/Pagination.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { WORK_MODES, formatExperience } from '../../config/jobs.js'

const MODES = [{ value: '', label: 'Any work mode' }, ...WORK_MODES]

// Public career site: open jobs of one company. Feed links keep ?source= so it reaches the form.
export default function CareerPage() {
  const { company } = useParams()
  const [params] = useSearchParams()
  const [page, setPage] = useState(1)
  const [filters, setFilters] = useState({ search: '', location: '', work_mode: '' })
  const { data, loading, error, reload } = useAsync(
    () => listPublicJobs(company, {
      page,
      search: filters.search || undefined,
      location: filters.location || undefined,
      work_mode: filters.work_mode || undefined,
    }),
    [company, page, filters],
  )
  const setFilter = (key) => (e) => {
    setPage(1)
    setFilters((f) => ({ ...f, [key]: e.target.value }))
  }
  const query = params.toString() ? `?${params}` : ''
  const companyName = data?.results?.[0]?.company

  return (
    <div className="flex w-full max-w-4xl flex-col gap-5">
      <header>
        <h1 className="text-2xl font-semibold text-slate-900">{companyName ? `Careers at ${companyName}` : 'Open positions'}</h1>
        <p className="mt-1 text-sm text-slate-500">Find a role and apply in two minutes. All you need is your CV.</p>
      </header>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <FormInput aria-label="Search jobs" placeholder="Job title or skill" value={filters.search} onChange={setFilter('search')} />
        <FormInput aria-label="Location" placeholder="Location" value={filters.location} onChange={setFilter('location')} />
        <Select aria-label="Work mode" options={MODES} value={filters.work_mode} onChange={setFilter('work_mode')} />
      </div>
      {loading && <Spinner label="Loading jobs" />}
      {error && <ErrorState error={error.status === 404 ? { message: 'This career page does not exist.' } : error} onRetry={error.status === 404 ? undefined : reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-briefcase" title="No open positions right now" text="Please check back soon." />}
      {data && data.results.length > 0 && (
        <ul className="flex flex-col gap-3">
          {data.results.map((job) => (
            <li key={job.slug}>
              <Link to={`/careers/${company}/jobs/${job.slug}${query}`} className="block rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-400">
                <p className="font-medium text-indigo-700">{job.title}</p>
                <p className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-600">
                  <span><i className="bi bi-geo-alt mr-1" aria-hidden="true" />{job.location || 'Anywhere'}</span>
                  <span><i className="bi bi-laptop mr-1" aria-hidden="true" />{WORK_MODES.find((m) => m.value === job.work_mode)?.label}</span>
                  <span><i className="bi bi-clock-history mr-1" aria-hidden="true" />{formatExperience(job.min_exp_months, job.max_exp_months)}</span>
                </p>
                <p className="mt-2 text-xs text-slate-500">{job.skills.slice(0, 6).join(' · ')}</p>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}
    </div>
  )
}
