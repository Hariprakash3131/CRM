import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listInterviews } from '../../api/interviews.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import InterviewDialog from '../../components/interviews/InterviewDialog.jsx'
import Button from '../../components/ui/Button.jsx'
import Calendar from '../../components/ui/Calendar.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { ROUNDS, addDays, dayLabel, isoDate, roundLabel, startOfWeek } from '../../config/interviews.js'

const TONE = { completed: 'green', no_show: 'red', cancelled: 'gray', in_progress: 'amber' }

// /app/interviews — one week at a time; interviews waiting for a slot are listed below.
export default function InterviewCalendarPage() {
  const { can } = useAuth()
  const navigate = useNavigate()
  const [week, setWeek] = useState(() => startOfWeek(new Date()))
  const [round, setRound] = useState('')
  const [open, setOpen] = useState(null)
  const range = { date_from: isoDate(week), date_to: isoDate(addDays(week, 6)) }
  const cal = useAsync(() => listInterviews({ ...range, round: round || undefined, page_size: 100 }), [range.date_from, round])
  const waiting = useAsync(() => listInterviews({ status: 'pending_slot', round: round || undefined, page_size: 100 }), [round])

  const events = (cal.data?.results || [])
    .filter((i) => i.scheduled_at)
    .map((i) => ({ id: i.id, start: i.scheduled_at, title: i.candidate_name, subtitle: `${roundLabel(i.round).split(' – ')[0]} · ${i.job_title}`, tone: TONE[i.status] || 'blue', interview: i }))
  const reload = () => { cal.reload(); waiting.reload() }

  return (
    <>
      <PageHeader
        title="Interviews"
        subtitle={`${dayLabel(week)} – ${dayLabel(addDays(week, 6))}`}
        actions={can('interviews.update') && <Button variant="secondary" icon="bi-calendar-plus" onClick={() => navigate('/app/interviews/availability')}>Availability & slots</Button>}
      />
      <div className="mb-4 flex flex-wrap items-end gap-2">
        <Button variant="secondary" icon="bi-chevron-left" aria-label="Previous week" onClick={() => setWeek((w) => addDays(w, -7))} />
        <Button variant="secondary" onClick={() => setWeek(startOfWeek(new Date()))}>This week</Button>
        <Button variant="secondary" icon="bi-chevron-right" aria-label="Next week" onClick={() => setWeek((w) => addDays(w, 7))} />
        <Select aria-label="Round" className="min-w-48" options={[{ value: '', label: 'All rounds' }, ...ROUNDS]} value={round} onChange={(e) => setRound(e.target.value)} />
      </div>
      {cal.loading && <Spinner label="Loading interviews" />}
      {cal.error && <ErrorState error={cal.error} onRetry={cal.reload} />}
      {cal.data && (
        <>
          {events.length === 0 && <p className="mb-3 rounded-lg border border-dashed border-slate-300 bg-white p-4 text-center text-sm text-slate-500">No interviews this week.</p>}
          <Calendar weekStart={week} events={events} onEventClick={(e) => setOpen(e.interview)} />
        </>
      )}

      <section className="mt-6">
        <h2 className="mb-2 font-semibold text-slate-900">Waiting for the candidate to pick a slot {waiting.data && <span className="text-slate-500">({waiting.data.count})</span>}</h2>
        {waiting.data?.results.length === 0 && <p className="text-sm text-slate-500">Nobody is waiting.</p>}
        <ul className="flex flex-col gap-2">
          {waiting.data?.results.map((i) => (
            <li key={i.id}>
              <button type="button" onClick={() => setOpen(i)} className="flex w-full flex-wrap justify-between gap-2 rounded-lg border border-slate-200 bg-white p-3 text-left text-sm hover:border-indigo-300">
                <span className="font-medium">{i.candidate_name}</span>
                <span className="text-slate-500">{roundLabel(i.round)} · {i.job_title}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
      {open && <InterviewDialog interview={open} onClose={() => setOpen(null)} onChanged={() => { setOpen(null); reload() }} />}
    </>
  )
}
