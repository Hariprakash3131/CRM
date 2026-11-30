import { useState } from 'react'
import { addAvailability, generateSlots, listAvailability, listSlots, removeAvailability, removeSlot } from '../../api/interviews.js'
import { listJobs } from '../../api/jobs.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { ROUNDS, addDays, dateTime, isoDate, roundLabel, timeOf } from '../../config/interviews.js'

const today = isoDate(new Date())
const toIso = (local) => (local ? new Date(local).toISOString() : '')

// /app/interviews/availability — my free hours, and slots cut from them for candidates.
export default function AvailabilityPage() {
  const { can } = useAuth()
  const { notify } = useToast()
  const avail = useAsync(() => listAvailability({ page_size: 100 }), [])
  const slots = useAsync(() => listSlots({ page_size: 100 }), [])
  const jobs = useAsync(() => (can('interviews.create') ? listJobs({ status: 'open', page_size: 100 }) : Promise.resolve(null)), [])
  const [range, setRange] = useState({ start: '', end: '' })
  const [gen, setGen] = useState({ round: 'round1', job: '', date_from: today, date_to: isoDate(addDays(new Date(), 4)), day_start: '10:00', day_end: '17:00', duration_min: 30, gap_min: 0, parallel: 1, weekdays_only: true })
  const [busy, setBusy] = useState('')
  const [errors, setErrors] = useState({})
  const setG = (k) => (e) => setGen((g) => ({ ...g, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))

  const run = async (name, fn, ok, after) => {
    setBusy(name)
    setErrors({})
    try {
      const res = await fn()
      notify(typeof ok === 'function' ? ok(res) : ok)
      after?.()
    } catch (err) {
      setErrors(err.fields || {})
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }
  const upcoming = (slots.data?.results || []).filter((s) => new Date(s.end_at) > new Date())

  return (
    <div className="flex flex-col gap-5">
      <PageHeader title="Availability and slots" subtitle="Add the hours you can interview; slots for candidates are cut from these hours" />

      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="mb-3 font-semibold text-slate-900">My availability</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
          <FormInput label="From" type="datetime-local" value={range.start} onChange={(e) => setRange((r) => ({ ...r, start: e.target.value }))} error={errors.start_at} />
          <FormInput label="To" type="datetime-local" value={range.end} onChange={(e) => setRange((r) => ({ ...r, end: e.target.value }))} error={errors.end_at} />
          <Button icon="bi-plus-lg" busy={busy === 'add'} disabled={!range.start || !range.end}
            onClick={() => run('add', () => addAvailability({ start_at: toIso(range.start), end_at: toIso(range.end) }), 'Availability added', () => { setRange({ start: '', end: '' }); avail.reload() })}>Add</Button>
        </div>
        {avail.loading && <Spinner label="Loading availability" />}
        {avail.error && <ErrorState error={avail.error} onRetry={avail.reload} />}
        {avail.data?.results.length === 0 && <p className="mt-3 text-sm text-slate-500">No availability added yet.</p>}
        <ul className="mt-3 flex flex-col gap-2">
          {avail.data?.results.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md bg-slate-50 px-3 py-2 text-sm">
              <span>{dateTime(a.start_at)} – {timeOf(a.end_at)}</span>
              <Button variant="ghost" icon="bi-trash" aria-label={`Remove availability ${dateTime(a.start_at)}`}
                onClick={() => run('del', () => removeAvailability(a.id), 'Availability removed', avail.reload)} />
            </li>
          ))}
        </ul>
      </section>

      {can('interviews.create') && (
        <section className="rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="mb-3 font-semibold text-slate-900">Generate slots</h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Select label="Round" options={ROUNDS} value={gen.round} onChange={setG('round')} />
            <Select label="Job" value={gen.job} onChange={setG('job')} options={[{ value: '', label: 'Any job' }, ...(jobs.data?.results || []).map((j) => ({ value: String(j.id), label: j.title }))]} />
            <FormInput label="Length (minutes)" type="number" min="15" max="120" value={gen.duration_min} onChange={setG('duration_min')} error={errors.duration_min} />
            <FormInput label="From date" type="date" value={gen.date_from} onChange={setG('date_from')} error={errors.date_from} />
            <FormInput label="To date" type="date" value={gen.date_to} onChange={setG('date_to')} error={errors.date_to} />
            <FormInput label="Gap between (minutes)" type="number" min="0" max="60" value={gen.gap_min} onChange={setG('gap_min')} />
            <FormInput label="Day starts" type="time" value={gen.day_start} onChange={setG('day_start')} />
            <FormInput label="Day ends" type="time" value={gen.day_end} onChange={setG('day_end')} />
            <FormInput label="Candidates at once (AI rounds)" type="number" min="1" max="20" value={gen.parallel} onChange={setG('parallel')} />
            <label className="flex min-h-10 items-center gap-2 text-sm sm:col-span-3"><input type="checkbox" checked={gen.weekdays_only} onChange={setG('weekdays_only')} />Weekdays only</label>
          </div>
          {errors.non_field_errors && <p className="mt-2 text-sm text-red-700">{[].concat(errors.non_field_errors).join(' ')}</p>}
          <Button className="mt-3" icon="bi-grid-3x3-gap" busy={busy === 'gen'}
            onClick={() => run('gen', () => generateSlots({ ...gen, job: gen.job ? Number(gen.job) : null, duration_min: Number(gen.duration_min), gap_min: Number(gen.gap_min), parallel: Number(gen.parallel) }),
              (res) => `${res.length} slots created`, slots.reload)}>
            Generate slots
          </Button>
        </section>
      )}

      <section>
        <h2 className="mb-2 font-semibold text-slate-900">Upcoming slots {slots.data && <span className="text-slate-500">({upcoming.length})</span>}</h2>
        {slots.loading && <Spinner label="Loading slots" />}
        {slots.error && <ErrorState error={slots.error} onRetry={slots.reload} />}
        {slots.data && upcoming.length === 0 && <EmptyState icon="bi-calendar-x" title="No upcoming slots" />}
        <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {upcoming.map((s) => (
            <li key={s.id} className="flex items-center justify-between gap-2 rounded-md border border-slate-200 bg-white px-3 py-2 text-sm">
              <span>
                {dateTime(s.start_at)}<br />
                <span className="text-xs text-slate-500">{roundLabel(s.round)}</span>
              </span>
              {s.is_booked ? <Badge tone="blue">Booked</Badge> : can('interviews.update') && (
                <Button variant="ghost" icon="bi-x-lg" aria-label={`Remove slot ${dateTime(s.start_at)}`} onClick={() => run('slot', () => removeSlot(s.id), 'Slot removed', slots.reload)} />
              )}
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
