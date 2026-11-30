import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { bookSlot, listFreeSlots, listMyInterviews, rescheduleOnce } from '../../api/interviews.js'
import useAsync from '../../hooks/useAsync.js'
import Button from '../../components/ui/Button.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import SlotPicker from '../../components/ui/SlotPicker.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { BOOKED, dateTime, roundLabel } from '../../config/interviews.js'

// /portal/interviews/:id/slots — book a slot, or move a booked interview once.
export default function SlotPickerPage() {
  const { id } = useParams()
  const mine = useAsync(() => listMyInterviews({ page_size: 50 }), [])
  const slots = useAsync(() => listFreeSlots(id), [id])
  const [slot, setSlot] = useState(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [done, setDone] = useState(null)
  const itv = mine.data?.results.find((i) => String(i.id) === String(id))

  if (mine.loading || slots.loading) return <Spinner label="Loading free times" />
  if (mine.error || slots.error) return <ErrorState error={mine.error || slots.error} onRetry={() => { mine.reload(); slots.reload() }} />
  if (!itv) return <ErrorState error={{ message: 'Interview not found.' }} />

  const moving = BOOKED.includes(itv.status)
  if (done) {
    return (
      <div role="status" className="mx-auto flex max-w-lg flex-col items-center gap-3 rounded-lg border border-emerald-200 bg-white p-6 text-center">
        <i className="bi bi-calendar-check text-4xl text-emerald-600" aria-hidden="true" />
        <h1 className="text-xl font-semibold text-slate-900">{moving ? 'Interview moved' : 'Interview booked'}</h1>
        <p className="text-sm text-slate-700">{dateTime(done.scheduled_at)} · {done.duration_min} minutes</p>
        <p className="text-sm text-slate-600">We have emailed you the details and will remind you a day and an hour before.</p>
        <Link to="/portal/interviews" className="text-sm text-indigo-700 underline">Back to my interviews</Link>
      </div>
    )
  }
  if (moving && itv.reschedule_count > 0) {
    return <ErrorState error={{ message: 'You have already changed this interview once. Please contact the recruiter to move it again.' }} />
  }

  const confirm = async () => {
    setBusy(true)
    setMessage('')
    try {
      setDone(await (moving ? rescheduleOnce(id, slot) : bookSlot(id, slot)))
    } catch (err) {
      setMessage(err.code === 'slot_taken' ? 'Someone just took that time. Please pick another.' : err.message)
      if (err.code === 'slot_taken') slots.reload()
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader title={moving ? 'Change your interview time' : 'Choose your interview time'}
        subtitle={`${roundLabel(itv.round)} · ${itv.job_title}${moving ? ` · now ${dateTime(itv.scheduled_at)}` : ''}`} />
      {moving && <p className="mb-4 rounded-md bg-amber-50 p-3 text-sm text-amber-900">You can change the time only once.</p>}
      {slots.data.length === 0 ? (
        <EmptyState icon="bi-calendar-x" title="No free times right now" text="We will email you when new times are added." />
      ) : (
        <SlotPicker slots={slots.data} value={slot} onChange={setSlot} />
      )}
      {message && <p role="alert" className="mt-4 rounded-md bg-red-50 p-3 text-sm text-red-800">{message}</p>}
      <div className="sticky bottom-0 mt-6 bg-slate-50 py-3">
        <Button className="w-full sm:w-auto" busy={busy} disabled={!slot} onClick={confirm}>{moving ? 'Move my interview' : 'Book this time'}</Button>
      </div>
    </>
  )
}
