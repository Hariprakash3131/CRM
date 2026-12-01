import { Link } from 'react-router-dom'
import { myOffers } from '../../api/hiring.js'
import useAsync from '../../hooks/useAsync.js'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import { date } from '../../config/hiring.js'

// /portal/offers
export default function MyOffersPage() {
  const { data, loading, error, reload } = useAsync(() => myOffers({ page_size: 20 }), [])
  return (
    <>
      <PageHeader title="My offers" />
      {loading && <Spinner label="Loading offers" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-envelope-open" title="No offers yet" />}
      <ul className="flex flex-col gap-3">
        {data?.results.map((o) => (
          <li key={o.id}>
            <Link to={`/portal/offers/${o.id}`} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-400">
              <span>
                <span className="block font-medium text-slate-900">{o.designation} · {o.company}</span>
                <span className="text-sm text-slate-600">{o.status === 'sent' ? `Reply by ${date(o.valid_until)}` : `Joining ${date(o.joining_date)}`}</span>
              </span>
              <StatusBadge status={o.status} />
            </Link>
          </li>
        ))}
      </ul>
    </>
  )
}
