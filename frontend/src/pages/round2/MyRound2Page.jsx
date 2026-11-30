import { Link } from 'react-router-dom'
import { listMyRound2 } from '../../api/round2.js'
import useAsync from '../../hooks/useAsync.js'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'

// /portal/round2 — the candidate's Round 2 tests.
export default function MyRound2Page() {
  const { data, loading, error, reload } = useAsync(() => listMyRound2({ page_size: 50 }), [])
  return (
    <>
      <PageHeader title="Round 2 tests" subtitle="Coding and practical tasks" />
      {loading && <Spinner label="Loading tests" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-code-square" title="No Round 2 tests" text="When you are invited to Round 2 it appears here." />}
      <ul className="flex flex-col gap-3">
        {data?.results.map((a) => (
          <li key={a.id}>
            <Link to={`/portal/round2/${a.id}`} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-400">
              <span className="font-medium text-slate-900">{a.title}</span>
              <StatusBadge status={a.status} />
            </Link>
          </li>
        ))}
      </ul>
    </>
  )
}
