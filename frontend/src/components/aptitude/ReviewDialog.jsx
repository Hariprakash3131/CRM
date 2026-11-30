import { useState } from 'react'
import Button from '../ui/Button.jsx'
import Modal from '../ui/Modal.jsx'
import Select from '../ui/Select.jsx'
import TextArea from '../ui/TextArea.jsx'
import { REVIEW_DECISIONS } from '../../config/aptitude.js'

// Recruiter review of a flagged test (rule 4: required before any rejection; reason is audited).
export default function ReviewDialog({ frozen, busy, error, onConfirm, onClose }) {
  const [decision, setDecision] = useState('valid')
  const [reason, setReason] = useState('')
  const [resume, setResume] = useState(false)
  return (
    <Modal open title="Review this test" onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button variant={decision === 'malpractice' ? 'danger' : 'primary'} busy={busy} disabled={!reason.trim()}
          onClick={() => onConfirm(decision, reason.trim(), decision === 'valid' && frozen && resume)}>Save review</Button></>}>
      <div className="flex flex-col gap-3">
        <p className="text-sm text-slate-600">Watch the clips first. Looking away alone is never a reason for malpractice.</p>
        <Select label="Decision" options={REVIEW_DECISIONS} value={decision} onChange={(e) => setDecision(e.target.value)} />
        {decision === 'valid' && frozen && (
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={resume} onChange={(e) => setResume(e.target.checked)} />
            Let the candidate continue the test with the time that was left
          </label>
        )}
        <TextArea label="Reason (required)" rows={4} value={reason} onChange={(e) => setReason(e.target.value)} error={error} />
      </div>
    </Modal>
  )
}
