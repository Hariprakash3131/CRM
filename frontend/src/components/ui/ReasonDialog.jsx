import { useState } from 'react'
import Button from './Button.jsx'
import Modal from './Modal.jsx'
import TextArea from './TextArea.jsx'

// Decisions and overrides need a written reason (CLAUDE.md rule 4); the API checks it too.
export default function ReasonDialog({ open, title, text, confirmLabel = 'Save', busy, error, onConfirm, onClose }) {
  const [reason, setReason] = useState('')
  const empty = !reason.trim()
  return (
    <Modal
      open={open}
      title={title}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={empty} onClick={() => onConfirm(reason.trim())}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      {text && <p className="mb-3 text-sm text-slate-600">{text}</p>}
      <TextArea
        label="Reason (required)"
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        error={error}
        rows={4}
      />
    </Modal>
  )
}
