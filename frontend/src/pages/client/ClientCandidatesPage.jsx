import { useState } from 'react'
import { clientCandidates, clientDecideCandidate } from '../../api/hiring.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import Modal from '../../components/ui/Modal.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Pagination from '../../components/ui/Pagination.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import TextArea from '../../components/ui/TextArea.jsx'
import { CLIENT_DECISIONS, date } from '../../config/hiring.js'

const ROUNDS = { screening_score: 'CV match', aptitude_percent: 'Aptitude', round1_score: 'Round 1', round2_percent: 'Round 2' }

// /client/candidates — candidates the agency shared (no contact details, no salary).
export default function ClientCandidatesPage() {
  const { can } = useAuth()
  const { notify } = useToast()
  const [page, setPage] = useState(1)
  const { data, loading, error, reload } = useAsync(() => clientCandidates({ page }), [page])
  const [deciding, setDeciding] = useState(null)
  const [decision, setDecision] = useState('approved')
  const [comment, setComment] = useState('')
  const [busy, setBusy] = useState(false)
  const needsComment = decision !== 'approved'

  const save = async () => {
    setBusy(true)
    try {
      await clientDecideCandidate(deciding.share_id, decision, comment.trim())
      notify('Saved; the agency has been told')
      setDeciding(null)
      reload()
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader title="Shared candidates" subtitle="Approve for interview, reject with a comment, or ask a question" />
      {loading && <Spinner label="Loading candidates" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-people" title="No candidates shared yet" />}
      <ul className="flex flex-col gap-3">
        {data?.results.map((c) => (
          <li key={c.share_id} className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="font-semibold text-slate-900">{c.candidate.name}</p>
                <p className="text-sm text-slate-600">{c.candidate.current_title || '–'} · {c.candidate.total_exp_months != null ? `${+(c.candidate.total_exp_months / 12).toFixed(1)} yrs` : '–'} · {c.job_title}</p>
              </div>
              <StatusBadge status={c.status} />
            </div>
            {c.screening && <p className="text-sm text-slate-700"><Badge tone="blue">Match {Math.round(c.screening.score)}%</Badge> {c.screening.reason}</p>}
            {Object.keys(c.rounds || {}).some((k) => ROUNDS[k]) && (
              <dl className="flex flex-wrap gap-2 text-xs">
                {Object.entries(c.rounds).filter(([k]) => ROUNDS[k]).map(([k, v]) => (
                  <div key={k} className="rounded bg-slate-100 px-2 py-1"><dt className="inline text-slate-500">{ROUNDS[k]}: </dt><dd className="inline font-medium">{Math.round(Number(v))}</dd></div>
                ))}
              </dl>
            )}
            {c.candidate.skills?.length > 0 && <p className="text-xs text-slate-500">{c.candidate.skills.join(' · ')}</p>}
            {c.note && <p className="text-sm text-slate-600">Agency note: {c.note}</p>}
            {c.feedback.length > 0 && (
              <ul className="flex flex-col gap-1 border-t border-slate-100 pt-2 text-sm">
                {c.feedback.map((f, i) => <li key={i}><StatusBadge status={f.decision} /> {f.comment} <span className="text-xs text-slate-500">{date(f.created_at)}</span></li>)}
              </ul>
            )}
            {can('interviews.feedback') && (
              <Button variant="secondary" className="self-start" onClick={() => { setDecision('approved'); setComment(''); setDeciding(c) }}>Give feedback</Button>
            )}
          </li>
        ))}
      </ul>
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}
      {deciding && (
        <Modal open title={`Feedback: ${deciding.candidate.name}`} onClose={() => setDeciding(null)}
          footer={<><Button variant="secondary" onClick={() => setDeciding(null)}>Cancel</Button>
            <Button variant={decision === 'rejected' ? 'danger' : 'primary'} busy={busy} disabled={needsComment && !comment.trim()} onClick={save}>Save</Button></>}>
          <div className="flex flex-col gap-3">
            <Select label="Your decision" options={CLIENT_DECISIONS} value={decision} onChange={(e) => setDecision(e.target.value)} />
            <TextArea label={needsComment ? 'Comment (required)' : 'Comment (optional)'} rows={4} value={comment} onChange={(e) => setComment(e.target.value)} />
          </div>
        </Modal>
      )}
    </>
  )
}
