import { useState } from 'react'
import Button from '../ui/Button.jsx'
import Modal from '../ui/Modal.jsx'
import Select from '../ui/Select.jsx'
import TextArea from '../ui/TextArea.jsx'
import { SCREENING_DECISIONS } from '../../config/candidates.js'

// Change the AI decision: a written reason is required and the API writes an audit row.
export default function OverrideDialog({ result, initialDecision, busy, error, onConfirm, onClose }) {
  const options = SCREENING_DECISIONS.filter((d) => d.value !== result.final_decision)
  const [decision, setDecision] = useState(initialDecision && initialDecision !== result.final_decision ? initialDecision : options[0].value)
  const [reason, setReason] = useState('')
  return (
    <Modal
      open
      title="Override AI decision"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy} disabled={!reason.trim()} onClick={() => onConfirm(decision, reason.trim())}>Save override</Button>
        </>
      }
    >
      <p className="mb-3 text-sm text-slate-600">
        AI score {Math.round(result.score)} for {result.job_title}. Your reason is saved in the audit log.
      </p>
      <div className="flex flex-col gap-3">
        <Select label="New decision" options={options} value={decision} onChange={(e) => setDecision(e.target.value)} />
        <TextArea label="Reason (required)" rows={4} value={reason} onChange={(e) => setReason(e.target.value)} error={error} />
      </div>
    </Modal>
  )
}
