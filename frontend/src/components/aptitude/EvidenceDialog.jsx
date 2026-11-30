import Button from '../ui/Button.jsx'
import Modal from '../ui/Modal.jsx'

// Shows a violation clip or screenshot from a short-lived link (the API logged this view).
export default function EvidenceDialog({ evidence, onClose }) {
  return (
    <Modal open title={`${evidence.label}: ${evidence.kind === 'clip' ? 'clip' : 'screenshot'}`} onClose={onClose}
      footer={<Button variant="secondary" onClick={onClose}>Close</Button>}>
      {evidence.kind === 'clip' ? (
        <video src={evidence.url} controls autoPlay className="w-full rounded-md bg-black" aria-label="Violation clip" />
      ) : (
        <img src={evidence.url} alt="Screen at the time of the violation" className="w-full rounded-md" />
      )}
      <p className="mt-2 text-xs text-slate-500">This link expires in 5 minutes. Your view is recorded in the audit log.</p>
    </Modal>
  )
}
