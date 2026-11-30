import { useState } from 'react'
import Button from '../ui/Button.jsx'
import Modal from '../ui/Modal.jsx'
import Select from '../ui/Select.jsx'
import TextArea from '../ui/TextArea.jsx'
import { CLOSE_REASONS } from '../../config/jobs.js'

export default function CloseJobDialog({ job, busy, onConfirm, onClose }) {
  const [reason, setReason] = useState(job.status === 'draft' ? 'cancelled' : 'filled')
  const [note, setNote] = useState('')
  const reasons = job.status === 'draft' ? CLOSE_REASONS.filter((r) => r.value === 'cancelled') : CLOSE_REASONS
  return (
    <Modal
      open
      title={`Close ${job.title}?`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="danger" busy={busy} onClick={() => onConfirm(reason, note.trim())}>Close job</Button>
        </>
      }
    >
      <p className="mb-3 text-sm text-slate-600">A closed job leaves the career page and cannot be reopened.</p>
      <div className="flex flex-col gap-3">
        <Select label="Reason" options={reasons} value={reason} onChange={(e) => setReason(e.target.value)} />
        <TextArea label="Note (optional)" rows={3} value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
    </Modal>
  )
}
