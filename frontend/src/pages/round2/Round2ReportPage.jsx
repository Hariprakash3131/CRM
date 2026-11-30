import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { getRound2Report, reviewRound2 } from '../../api/round2.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import PlagiarismDialog from '../../components/round2/PlagiarismDialog.jsx'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import EvidenceList from '../../components/ui/EvidenceList.jsx'
import Modal from '../../components/ui/Modal.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import ScoreRing from '../../components/ui/ScoreRing.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { statusLabel } from '../../components/ui/StatusBadge.jsx'
import TextArea from '../../components/ui/TextArea.jsx'
import { kindLabel } from '../../config/round2.js'

const FLAG_TEXT = { copy_paste: 'Many pastes', tab_switch: 'Many tab switches', runner_error: 'Code runner errors', plagiarism: 'Similar to another candidate' }
const time = (v) => new Date(v).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })

// /app/round2/:id/report — scores from the test cases, the AI's evaluation with evidence,
// integrity events and plagiarism; a person decides flagged tests with a reason.
export default function Round2ReportPage() {
  const { id } = useParams()
  const { can } = useAuth()
  const { notify } = useToast()
  const { data, loading, error, reload } = useAsync(() => getRound2Report(id), [id])
  const [plag, setPlag] = useState(null)
  const [reviewing, setReviewing] = useState(false)
  const [decision, setDecision] = useState('pass')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)

  const review = async () => {
    setBusy(true)
    try {
      await reviewRound2(id, decision, reason.trim())
      notify('Decision saved')
      setReviewing(false)
      reload()
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <Spinner label="Loading report" />
  if (error) return <ErrorState error={error} onRetry={reload} />
  const { attempt: a, report: r, submissions, events } = data
  const details = r?.details || {}
  const evaluation = details.evaluation || {}
  const subFor = (problem) => submissions.find((s) => s.problem === problem)

  return (
    <div className="flex flex-col gap-4">
      <PageHeader title={`Round 2: ${a.candidate_name}`}
        subtitle={<>{a.title} · {statusLabel(a.status)} · <Link to={`/app/candidates/${a.candidate}`} className="text-indigo-700 hover:underline">Candidate profile</Link></>}
        actions={can('interviews.update') && a.review_status === 'pending' && <Button icon="bi-clipboard-check" onClick={() => setReviewing(true)}>Decide</Button>} />
      {!r ? (
        <p className="rounded-lg border border-dashed border-slate-300 bg-white p-4 text-sm text-slate-600">
          {a.status === 'in_progress' || a.status === 'not_started' ? 'The candidate has not finished yet.' : 'The report is being prepared. Check again in a minute.'}
        </p>
      ) : (
        <>
          <section className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-4 sm:flex-row">
            <div className="flex items-center gap-3">
              <ScoreRing score={r.score} label="Score %" />
              <div className="flex flex-col items-start gap-1 text-sm">
                <Badge tone={r.passed ? 'green' : 'red'}>{r.passed ? 'Pass' : 'Fail'}</Badge>
                <span className="text-slate-500">Pass mark {details.pass_percent}%</span>
                <Badge tone={a.review_status === 'pending' ? 'amber' : 'gray'}>Review: {statusLabel(a.review_status)}</Badge>
              </div>
            </div>
            <div className="flex-1 text-sm">
              <p className="text-slate-800">{evaluation.summary || r.summary}</p>
              {evaluation.strengths?.length > 0 && <p className="mt-2"><span className="font-medium text-emerald-700">Strengths:</span> {evaluation.strengths.join('; ')}</p>}
              {evaluation.risks?.length > 0 && <p className="mt-1"><span className="font-medium text-red-700">Risks:</span> {evaluation.risks.join('; ')}</p>}
              {evaluation.reason && <p className="mt-1 text-slate-600"><span className="font-medium">Why:</span> {evaluation.reason}</p>}
            </div>
          </section>
          {details.flags?.length > 0 && (
            <p role="status" className="rounded-md bg-amber-50 p-3 text-sm text-amber-900">
              Flags: {details.flags.map((f) => `${FLAG_TEXT[f.kind] || f.kind}${f.count ? ` (${f.count})` : ''}`).join(' · ')}. A person decides before any rejection.
            </p>
          )}
          {a.review_reason && <p className="rounded-md bg-slate-100 p-3 text-sm">Decision reason: {a.review_reason}</p>}
          {evaluation.evidence?.length > 0 && <section className="rounded-lg border border-slate-200 bg-white p-4"><EvidenceList items={evaluation.evidence} /></section>}

          <section className="flex flex-col gap-3">
            <h2 className="font-semibold text-slate-900">Tasks</h2>
            {(details.tasks || []).map((t) => {
              const sub = subFor(t.problem)
              return (
                <article key={t.problem} className="rounded-lg border border-slate-200 bg-white p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="font-medium text-slate-900">{t.title}</p>
                      <p className="text-xs text-slate-500">{kindLabel(t.kind)}{t.tests_total ? ` · ${t.tests_passed} of ${t.tests_total} test cases` : ''}</p>
                    </div>
                    <Badge tone={t.score >= t.max_score * 0.6 ? 'green' : t.score > 0 ? 'amber' : 'red'}>{t.score} / {t.max_score}</Badge>
                  </div>
                  {t.ai_reason && <p className="mt-2 text-sm text-slate-600">{t.ai_reason}</p>}
                  {sub?.code && (
                    <details className="mt-2">
                      <summary className="cursor-pointer text-sm text-indigo-700">Show the submitted {sub.language_id ? 'code' : 'answer'}</summary>
                      <pre className="mt-2 max-h-80 overflow-auto rounded bg-slate-900 p-3 text-xs text-slate-100">{sub.code}</pre>
                    </details>
                  )}
                  {sub && (
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      {sub.plagiarism_flagged && <Badge tone="red">Similar to another candidate</Badge>}
                      {sub.language_id ? <Button variant="secondary" icon="bi-files" onClick={() => setPlag(sub)}>Similar code</Button> : null}
                    </div>
                  )}
                </article>
              )
            })}
          </section>
        </>
      )}

      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="mb-2 font-semibold text-slate-900">Integrity log</h2>
        {events.length === 0 ? <p className="text-sm text-slate-500">No copy, paste or tab switches recorded.</p> : (
          <ul className="flex flex-col gap-1 text-sm">
            {events.map((e, i) => <li key={i}>{time(e.occurred_at)} · {statusLabel(e.kind)}{e.detail?.chars ? ` (${e.detail.chars} characters)` : ''}</li>)}
          </ul>
        )}
      </section>

      {plag && <PlagiarismDialog submission={plag} onClose={() => setPlag(null)} />}
      {reviewing && (
        <Modal open title="Round 2 decision" onClose={() => setReviewing(false)}
          footer={<><Button variant="secondary" onClick={() => setReviewing(false)}>Cancel</Button>
            <Button variant={decision === 'fail' ? 'danger' : 'primary'} busy={busy} disabled={!reason.trim()} onClick={review}>Save decision</Button></>}>
          <div className="flex flex-col gap-3">
            <Select label="Decision" value={decision} onChange={(e) => setDecision(e.target.value)} options={[{ value: 'pass', label: 'Pass' }, { value: 'fail', label: 'Fail' }]} />
            <TextArea label="Reason (required)" rows={4} value={reason} onChange={(e) => setReason(e.target.value)} />
          </div>
        </Modal>
      )}
    </div>
  )
}
