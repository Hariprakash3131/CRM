import { Link, useParams, useSearchParams } from 'react-router-dom'
import { getPublicJob } from '../../api/jobs.js'
import useAsync from '../../hooks/useAsync.js'
import ErrorState from '../../components/ui/ErrorState.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { WORK_MODES, formatExperience } from '../../config/jobs.js'

export default function PublicJobPage() {
  const { company, slug } = useParams()
  const [params] = useSearchParams()
  const { data: job, loading, error, reload } = useAsync(() => getPublicJob(company, slug), [company, slug])
  const query = params.toString() ? `?${params}` : ''

  if (loading) return <Spinner label="Loading job" />
  if (error) {
    return (
      <div className="flex w-full max-w-3xl flex-col gap-3">
        <ErrorState error={error.status === 404 ? { message: 'This job is no longer open.' } : error} onRetry={error.status === 404 ? undefined : reload} />
        <Link to={`/careers/${company}`} className="text-sm text-indigo-700 hover:underline">See all open positions</Link>
      </div>
    )
  }

  const apply = `/careers/${company}/jobs/${slug}/apply${query}`
  return (
    <article className="flex w-full max-w-3xl flex-col gap-5">
      <Link to={`/careers/${company}${query}`} className="text-sm text-indigo-700 hover:underline">
        <i className="bi bi-arrow-left mr-1" aria-hidden="true" />All jobs at {job.company}
      </Link>
      <header className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">{job.title}</h1>
          <p className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-600">
            <span>{job.company}</span>
            <span><i className="bi bi-geo-alt mr-1" aria-hidden="true" />{job.location || 'Anywhere'}</span>
            <span>{WORK_MODES.find((m) => m.value === job.work_mode)?.label}</span>
            <span>{formatExperience(job.min_exp_months, job.max_exp_months)}</span>
            <span>{job.openings} opening{job.openings === 1 ? '' : 's'}</span>
          </p>
        </div>
        <Link to={apply} className="inline-flex min-h-11 shrink-0 items-center justify-center rounded-md bg-indigo-600 px-5 text-sm font-medium text-white hover:bg-indigo-700">
          Apply now
        </Link>
      </header>
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="mb-2 font-semibold text-slate-900">About the role</h2>
        <p className="text-sm whitespace-pre-line text-slate-700">{job.description}</p>
        {job.qualification && <p className="mt-3 text-sm text-slate-700"><span className="font-medium">Qualification:</span> {job.qualification}</p>}
        <h2 className="mt-4 mb-2 font-semibold text-slate-900">Skills</h2>
        <div className="flex flex-wrap gap-2">
          {job.skills.map((s) => <span key={s} className="rounded-full bg-indigo-50 px-3 py-1 text-xs text-indigo-800">{s}</span>)}
        </div>
        {job.rounds.length > 0 && (
          <>
            <h2 className="mt-4 mb-2 font-semibold text-slate-900">Hiring steps</h2>
            <ol className="list-decimal pl-5 text-sm text-slate-700">
              {job.rounds.map((r) => <li key={r}>{r}</li>)}
            </ol>
          </>
        )}
      </section>
      <Link to={apply} className="inline-flex min-h-11 items-center justify-center rounded-md bg-indigo-600 px-5 text-sm font-medium text-white hover:bg-indigo-700 sm:hidden">
        Apply now
      </Link>
    </article>
  )
}
