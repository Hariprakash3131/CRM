import { useState } from 'react'
import { listNotifications, markAllNotificationsRead, markNotificationRead } from '../api/platform.js'
import useAsync from '../hooks/useAsync.js'
import Button from '../components/ui/Button.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import ErrorState from '../components/ui/ErrorState.jsx'
import PageHeader from '../components/ui/PageHeader.jsx'
import Pagination from '../components/ui/Pagination.jsx'
import Spinner from '../components/ui/Spinner.jsx'

export default function NotificationsPage() {
  const [page, setPage] = useState(1)
  const { data, loading, error, reload } = useAsync(() => listNotifications({ page }), [page])
  const readOne = async (n) => {
    if (!n.is_read) await markNotificationRead(n.id).catch(() => {})
    reload()
  }
  const readAll = async () => {
    await markAllNotificationsRead().catch(() => {})
    reload()
  }
  return (
    <>
      <PageHeader
        title="Notifications"
        actions={
          <Button variant="secondary" icon="bi-check2-all" onClick={readAll}>
            Mark all read
          </Button>
        }
      />
      {loading && <Spinner />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-bell" title="No notifications yet" />}
      {data && data.results.length > 0 && (
        <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white">
          {data.results.map((n) => (
            <li key={n.id}>
              <button type="button" onClick={() => readOne(n)} className={`flex w-full flex-col items-start gap-1 px-4 py-3 text-left ${n.is_read ? '' : 'bg-indigo-50/60'}`}>
                <span className="font-medium text-slate-800">{n.title}</span>
                {n.body && <span className="text-sm text-slate-500">{n.body}</span>}
                <span className="text-xs text-slate-400">{new Date(n.created_at).toLocaleString()}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}
    </>
  )
}
