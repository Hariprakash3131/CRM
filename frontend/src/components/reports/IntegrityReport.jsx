import { Link } from 'react-router-dom'
import { getIntegrity } from '../../api/reports.js'
import useAsync from '../../hooks/useAsync.js'
import EmptyState from '../ui/EmptyState.jsx'
import ErrorState from '../ui/ErrorState.jsx'
import Spinner from '../ui/Spinner.jsx'
import { statusLabel } from '../ui/StatusBadge.jsx'

// Proctoring reviews waiting (ids only: the reporting views hold no personal data).
export default function IntegrityReport({ params }) {
  const { data, loading, error, reload } = useAsync(() => getIntegrity(params), [JSON.stringify(params)])
  if (loading && !data) return <Spinner label="Loading integrity reviews" />
  if (error) return <ErrorState error={error} onRetry={reload} />
  if (!data.attempts.length) return <EmptyState icon="bi-shield-check" title="No tests waiting for review" />
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-slate-700"><b>{data.pending}</b> flagged tests wait for a recruiter. No candidate is rejected before the review.</p>
      <ul className="flex flex-col gap-2">
        {data.attempts.map((a) => (
          <li key={a.attempt_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white p-3 text-sm">
            <Link to={`/app/aptitude/attempts/${a.attempt_id}`} className="font-medium text-indigo-700 hover:underline">Test #{a.attempt_id}</Link>
            <span className="text-slate-600">{statusLabel(a.status)} · {a.strikes} strikes · integrity {a.integrity_score}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
