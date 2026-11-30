import { getPlagiarism } from '../../api/round2.js'
import useAsync from '../../hooks/useAsync.js'
import Badge from '../ui/Badge.jsx'
import Button from '../ui/Button.jsx'
import ErrorState from '../ui/ErrorState.jsx'
import Modal from '../ui/Modal.jsx'
import Spinner from '../ui/Spinner.jsx'

// Matches between this submission and other candidates' code (normalised token similarity).
export default function PlagiarismDialog({ submission, onClose }) {
  const { data, loading, error, reload } = useAsync(() => getPlagiarism(submission.id), [submission.id])
  return (
    <Modal open title="Similar code from other candidates" onClose={onClose} footer={<Button variant="secondary" onClick={onClose}>Close</Button>}>
      {loading && <Spinner label="Loading matches" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <p className="text-sm text-slate-600">No similar code found.</p>}
      <ul className="flex flex-col gap-4">
        {data?.results.map((m) => (
          <li key={m.id} className="flex flex-col gap-2">
            <p className="flex items-center gap-2 text-sm">
              <Badge tone={m.flagged ? 'red' : 'gray'}>{Math.round(Number(m.similarity) * 100)}% similar</Badge>
              Candidate #{m.other_candidate}
            </p>
            <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
              <div><p className="text-xs text-slate-500">This candidate</p><pre className="max-h-64 overflow-auto rounded bg-slate-900 p-2 text-xs text-slate-100">{submission.code}</pre></div>
              <div><p className="text-xs text-slate-500">Other candidate</p><pre className="max-h-64 overflow-auto rounded bg-slate-900 p-2 text-xs text-slate-100">{m.other_code}</pre></div>
            </div>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-slate-500">Similar code is a reason to look closer, not proof. Decide with a reason.</p>
    </Modal>
  )
}
