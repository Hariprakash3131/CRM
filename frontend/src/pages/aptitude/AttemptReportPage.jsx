import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { getAttemptReport, getEvidenceUrl, reviewAttempt } from '../../api/aptitude.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import EvidenceDialog from '../../components/aptitude/EvidenceDialog.jsx'
import ReviewDialog from '../../components/aptitude/ReviewDialog.jsx'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import DataTable from '../../components/ui/DataTable.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import ScoreRing from '../../components/ui/ScoreRing.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { statusLabel } from '../../components/ui/StatusBadge.jsx'
import { formatMs } from '../../config/aptitude.js'

const REVIEW_TONE = { pending: 'amber', valid: 'green', malpractice: 'red', not_required: 'gray' }
const RESULT_TONE = { correct: 'green', wrong: 'red', skipped: 'gray' }
const time = (v) => (v ? new Date(v).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '–')

function Stat({ label, children }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3">
      <p className="text-xs text-slate-500">{label}</p>
      <div className="mt-1 text-lg font-semibold text-slate-900">{children}</div>
    </div>
  )
}

// /app/aptitude/attempts/:id — score, answers, violation timeline with clips, review.
export default function AttemptReportPage() {
  const { id } = useParams()
  const { can } = useAuth()
  const { notify } = useToast()
  const { data: r, loading, error, reload, } = useAsync(() => getAttemptReport(id), [id])
  const [reviewing, setReviewing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [reasonError, setReasonError] = useState(null)
  const [evidence, setEvidence] = useState(null)
  const [opening, setOpening] = useState(null)

  const open = async (v, kind) => {
    setOpening(`${v.id}-${kind}`)
    try {
      setEvidence({ kind, label: v.label, url: await getEvidenceUrl(id, v.id, kind) })
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setOpening(null)
    }
  }
  const review = async (decision, reason, resume) => {
    setBusy(true)
    setReasonError(null)
    try {
      await reviewAttempt(id, decision, reason, resume)
      notify('Review saved')
      setReviewing(false)
      reload()
    } catch (err) {
      setReasonError(err.fields?.reason || null)
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <Spinner label="Loading report" />
  if (error) return <ErrorState error={error} onRetry={reload} />

  const columns = [
    { key: 'order', label: '#', render: (q) => q.order },
    { key: 'text', label: 'Question', primary: true, render: (q) => <span className="line-clamp-2">{q.text}</span> },
    { key: 'difficulty', label: 'Difficulty' },
    { key: 'result', label: 'Result', render: (q) => <Badge tone={RESULT_TONE[q.result]}>{q.result}</Badge> },
    { key: 'marks', label: 'Marks' },
    { key: 'time_ms', label: 'Time', render: (q) => formatMs(q.time_ms) },
  ]

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={`Test report #${r.attempt_id}`}
        subtitle={<>{r.test} · <Link to={`/app/candidates/${r.candidate_id}`} className="text-indigo-700 hover:underline">Candidate profile</Link></>}
        actions={can('proctoring.review') && r.review_status === 'pending' && (
          <Button icon="bi-clipboard-check" onClick={() => { setReasonError(null); setReviewing(true) }}>Review</Button>
        )}
      />
      {r.review_status === 'pending' && (
        <p role="status" className="rounded-md bg-amber-50 p-3 text-sm text-amber-900">
          This test has violations and waits for a recruiter review. No decision is made before the review.
        </p>
      )}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="col-span-2 flex items-center gap-4 rounded-lg border border-slate-200 bg-white p-3 sm:col-span-1">
          <ScoreRing score={r.percent} label="Score %" size={64} />
          <div className="text-sm text-slate-600">
            Pass mark {r.pass_percent}%<br />
            {r.passed === true && <Badge tone="green">Passed</Badge>}
            {r.passed === false && <Badge tone="red">Not passed</Badge>}
            {r.passed == null && <Badge>Waiting</Badge>}
          </div>
        </div>
        <Stat label="Integrity score">{r.integrity_score ?? '–'} / 100</Stat>
        <Stat label="Strikes">{r.strikes} of 3</Stat>
        <Stat label="Review"><Badge tone={REVIEW_TONE[r.review_status]}>{statusLabel(r.review_status)}</Badge></Stat>
      </div>
      <p className="text-sm text-slate-600">
        Status: {statusLabel(r.status)} · {r.counts.correct} correct, {r.counts.wrong} wrong, {r.counts.skipped} skipped
        {r.score != null && ` · ${r.score} of ${r.max_score} marks`}
      </p>
      {r.review_reason && <p className="rounded-md bg-slate-100 p-3 text-sm text-slate-700">Review reason: {r.review_reason}</p>}

      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="mb-3 font-semibold text-slate-900">Violation timeline</h2>
        {r.violations.length === 0 ? (
          <p className="text-sm text-slate-500">No violations.</p>
        ) : (
          <ol className="relative flex flex-col gap-4 border-l border-slate-200 pl-5">
            {r.violations.map((v) => (
              <li key={v.id} className="relative">
                <span className="absolute top-1 -left-[25px] h-2.5 w-2.5 rounded-full bg-amber-500" aria-hidden="true" />
                <p className="text-sm font-medium text-slate-800">{v.label}</p>
                <p className="text-xs text-slate-500">{time(v.occurred_at)} · strike {v.strike_no ?? '–'} · {v.points} points</p>
                {can('proctoring.read') && (v.has_clip || v.has_screenshot) && (
                  <div className="mt-1 flex flex-wrap gap-2">
                    {v.has_clip && <Button variant="secondary" icon="bi-play-circle" busy={opening === `${v.id}-clip`} onClick={() => open(v, 'clip')}>Clip</Button>}
                    {v.has_screenshot && <Button variant="secondary" icon="bi-image" busy={opening === `${v.id}-screenshot`} onClick={() => open(v, 'screenshot')}>Screenshot</Button>}
                  </div>
                )}
                {!v.has_clip && !v.has_screenshot && <p className="text-xs text-slate-400">No clip saved (or deleted after the retention period).</p>}
              </li>
            ))}
          </ol>
        )}
      </section>

      <section>
        <h2 className="mb-3 font-semibold text-slate-900">Answers</h2>
        <DataTable columns={columns} rows={r.questions} rowKey="question_id" />
      </section>

      {reviewing && <ReviewDialog frozen={r.status === 'frozen'} busy={busy} error={reasonError} onConfirm={review} onClose={() => setReviewing(false)} />}
      {evidence && <EvidenceDialog evidence={evidence} onClose={() => setEvidence(null)} />}
    </div>
  )
}
