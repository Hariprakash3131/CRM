import { useState } from 'react'
import { Link } from 'react-router-dom'
import { listSlots, markNoShow, rescheduleInterview } from '../../api/interviews.js'
import useAuth from '../../auth/useAuth.js'
import useToast from '../toast/useToast.js'
import Button from '../ui/Button.jsx'
import Modal from '../ui/Modal.jsx'
import SlotPicker from '../ui/SlotPicker.jsx'
import Spinner from '../ui/Spinner.jsx'
import StatusBadge from '../ui/StatusBadge.jsx'
import TextArea from '../ui/TextArea.jsx'
import { BOOKED, dateTime, roundLabel } from '../../config/interviews.js'

// One interview from the calendar: details, scorecard link, staff move (with reason), no-show.
export default function InterviewDialog({ interview: itv, onChanged, onClose }) {
  const { can } = useAuth()
  const { notify } = useToast()
  const [moving, setMoving] = useState(false)
  const [slots, setSlots] = useState(null)
  const [slot, setSlot] = useState(null)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const canUpdate = can('interviews.update')
  const booked = BOOKED.includes(itv.status)

  const openMove = async () => {
    setMoving(true)
    try {
      setSlots((await listSlots({ round: itv.round, free: true, page_size: 100 })).results)
    } catch (err) {
      notify(err.message, 'error')
    }
  }
  const run = async (fn, ok) => {
    setBusy(true)
    try {
      await fn()
      notify(ok)
      onChanged()
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open title={`${itv.candidate_name} · ${roundLabel(itv.round)}`} onClose={onClose}
      footer={<Button variant="secondary" onClick={onClose}>Close</Button>}>
      <dl className="grid grid-cols-2 gap-3 text-sm">
        <div><dt className="text-xs text-slate-500">Job</dt><dd>{itv.job_title}</dd></div>
        <div><dt className="text-xs text-slate-500">Status</dt><dd><StatusBadge status={itv.status} /></dd></div>
        <div><dt className="text-xs text-slate-500">When</dt><dd>{dateTime(itv.scheduled_at)} ({itv.duration_min} min)</dd></div>
        <div><dt className="text-xs text-slate-500">Type</dt><dd>{itv.kind === 'ai' ? 'AI interview' : 'With an interviewer'}</dd></div>
        <div><dt className="text-xs text-slate-500">Rescheduled by candidate</dt><dd>{itv.reschedule_count} of 1</dd></div>
        <div><dt className="text-xs text-slate-500">No-shows</dt><dd>{itv.no_show_count}</dd></div>
        {itv.result && <div><dt className="text-xs text-slate-500">Result</dt><dd className="font-medium">{itv.result === 'pass' ? 'Pass' : 'Fail'}{itv.score != null ? ` · ${Math.round(itv.score)}%` : ''}</dd></div>}
        {itv.meeting_link && <div className="col-span-2"><dt className="text-xs text-slate-500">Meeting link</dt><dd><a href={itv.meeting_link} target="_blank" rel="noreferrer" className="break-all text-indigo-700 underline">{itv.meeting_link}</a></dd></div>}
      </dl>
      <div className="mt-4 flex flex-wrap gap-2">
        {itv.status === 'completed' && itv.kind === 'ai' && (
          <Link to={`/app/interviews/${itv.id}/scorecard`} className="inline-flex min-h-10 items-center gap-2 rounded-md bg-indigo-600 px-4 text-sm font-medium text-white">
            <i className="bi bi-clipboard-data" aria-hidden="true" />Scorecard
          </Link>
        )}
        <Link to={`/app/candidates/${itv.candidate}`} className="inline-flex min-h-10 items-center rounded-md border border-slate-300 px-4 text-sm">Candidate</Link>
        {canUpdate && booked && !moving && <Button variant="secondary" icon="bi-calendar2-week" onClick={openMove}>Move</Button>}
        {canUpdate && booked && <Button variant="secondary" busy={busy && !moving} onClick={() => run(() => markNoShow(itv.id), 'Marked as no-show')}>No-show</Button>}
      </div>
      {moving && (
        <div className="mt-4 flex flex-col gap-3 border-t border-slate-200 pt-4">
          <p className="text-sm text-slate-600">Moving by staff does not use the candidate's one reschedule.</p>
          {!slots && <Spinner label="Loading free slots" />}
          {slots && slots.length === 0 && <p className="text-sm text-slate-500">No free slots. Generate slots first.</p>}
          {slots && slots.length > 0 && <SlotPicker slots={slots} value={slot} onChange={setSlot} />}
          <TextArea label="Reason (required)" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
          <Button busy={busy} disabled={!slot || !reason.trim()} className="self-start"
            onClick={() => run(() => rescheduleInterview(itv.id, slot, reason.trim()), 'Interview moved')}>Move interview</Button>
        </div>
      )}
    </Modal>
  )
}
