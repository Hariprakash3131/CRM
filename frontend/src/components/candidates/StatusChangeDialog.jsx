import { useState } from 'react'
import Button from '../ui/Button.jsx'
import Modal from '../ui/Modal.jsx'
import Select from '../ui/Select.jsx'
import TextArea from '../ui/TextArea.jsx'
import { MANUAL_STATUSES } from '../../config/candidates.js'

// Reject / hold / withdraw one application. The reason is required and kept in the history.
export default function StatusChangeDialog({ title, initialStatus = 'rejected', fixedStatus, busy, error, onConfirm, onClose }) {
  const [status, setStatus] = useState(fixedStatus || initialStatus)
  const [reason, setReason] = useState('')
  const label = MANUAL_STATUSES.find((s) => s.value === status)?.label || 'Save'
  return (
    <Modal
      open
      title={title}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant={status === 'rejected' ? 'danger' : 'primary'} busy={busy} disabled={!reason.trim()} onClick={() => onConfirm(status, reason.trim())}>
            {label}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        {!fixedStatus && <Select label="Change to" options={MANUAL_STATUSES} value={status} onChange={(e) => setStatus(e.target.value)} />}
        <TextArea label="Reason (required)" rows={4} value={reason} onChange={(e) => setReason(e.target.value)} error={error} />
      </div>
    </Modal>
  )
}
