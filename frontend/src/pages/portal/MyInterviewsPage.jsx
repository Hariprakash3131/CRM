import { Link } from 'react-router-dom'
import { listMyInterviews } from '../../api/interviews.js'
import useAsync from '../../hooks/useAsync.js'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import { BOOKED, dateTime, roundLabel } from '../../config/interviews.js'

const linkCls = 'inline-flex min-h-11 items-center justify-center gap-2 rounded-md px-4 text-sm font-medium'

// /portal/interviews — the candidate's interviews with the next step for each.
export default function MyInterviewsPage() {
  const { data, loading, error, reload } = useAsync(() => listMyInterviews({ page_size: 50 }), [])
  return (
    <>
      <PageHeader title="My interviews" subtitle="Pick a time, change it once, or join when it starts" />
      {loading && <Spinner label="Loading interviews" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-calendar-event" title="No interviews yet" text="When you are invited to an interview it appears here." />}
      <ul className="flex flex-col gap-3">
        {data?.results.map((i) => (
          <li key={i.id} className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="font-semibold text-slate-900">{roundLabel(i.round)}</p>
                <p className="text-sm text-slate-600">{i.job_title}</p>
              </div>
              <StatusBadge status={i.status} />
            </div>
            {i.scheduled_at && <p className="text-sm text-slate-700"><i className="bi bi-clock mr-1" aria-hidden="true" />{dateTime(i.scheduled_at)} · {i.duration_min} minutes</p>}
            <div className="flex flex-wrap gap-2">
              {i.status === 'pending_slot' && (
                <Link to={`/portal/interviews/${i.id}/slots`} className={`${linkCls} bg-indigo-600 text-white`}><i className="bi bi-calendar-plus" aria-hidden="true" />Choose a time</Link>
              )}
              {BOOKED.includes(i.status) && i.reschedule_count === 0 && (
                <Link to={`/portal/interviews/${i.id}/slots`} className={`${linkCls} border border-slate-300 text-slate-700`}>Change time (once)</Link>
              )}
              {i.kind === 'ai' && (BOOKED.includes(i.status) || i.status === 'in_progress') && (
                <Link to={`/portal/ai-interview/${i.id}`} className={`${linkCls} bg-indigo-600 text-white`}><i className="bi bi-camera-video" aria-hidden="true" />Join AI interview</Link>
              )}
              {i.kind === 'human' && i.meeting_link && BOOKED.includes(i.status) && (
                <a href={i.meeting_link} target="_blank" rel="noreferrer" className={`${linkCls} bg-indigo-600 text-white`}><i className="bi bi-camera-video" aria-hidden="true" />Join meeting</a>
              )}
            </div>
          </li>
        ))}
      </ul>
    </>
  )
}
