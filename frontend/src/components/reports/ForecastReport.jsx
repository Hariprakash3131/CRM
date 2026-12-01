import { Link } from 'react-router-dom'
import { getForecast } from '../../api/reports.js'
import useAsync from '../../hooks/useAsync.js'
import Badge from '../ui/Badge.jsx'
import EmptyState from '../ui/EmptyState.jsx'
import ErrorState from '../ui/ErrorState.jsx'
import Spinner from '../ui/Spinner.jsx'
import { days } from '../../config/reports.js'

const d = (v) => (v ? new Date(v).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : '–')

// Simple, explained forecast: median past time-to-hire added to each job's publish date.
export default function ForecastReport({ params }) {
  const { data, loading, error, reload } = useAsync(() => getForecast(params), [JSON.stringify(params)])
  if (loading && !data) return <Spinner label="Loading forecast" />
  if (error) return <ErrorState error={error} onRetry={reload} />
  return (
    <div className="flex flex-col gap-4">
      <p className="rounded-md bg-slate-100 p-3 text-sm text-slate-700"><i className="bi bi-info-circle mr-1" aria-hidden="true" />How it works: {data.basis}</p>
      {data.jobs.length === 0 ? <EmptyState icon="bi-calendar-range" title="No open jobs to forecast" /> : (
        <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {data.jobs.map((j) => (
            <li key={j.job_id} className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <Link to={`/app/jobs/${j.job_id}`} className="font-medium text-indigo-700 hover:underline">{j.job}</Link>
                {j.overdue ? <Badge tone="red"><i className="bi bi-exclamation-octagon mr-1" aria-hidden="true" />Overdue</Badge> : <Badge tone="green">{j.days_left} days left</Badge>}
              </div>
              <dl className="mt-2 grid grid-cols-3 gap-2 text-sm">
                <div><dt className="text-xs text-slate-500">Published</dt><dd>{d(j.published_date)}</dd></div>
                <div><dt className="text-xs text-slate-500">Expected fill</dt><dd>{d(j.expected_fill_date)}</dd></div>
                <div><dt className="text-xs text-slate-500">Openings</dt><dd>{j.openings}</dd></div>
              </dl>
            </li>
          ))}
        </ul>
      )}
      <p className="text-xs text-slate-500">Based on {data.based_on_hires} past hires · median {days(data.median_days_to_hire)}.</p>
    </div>
  )
}
