import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { absoluteUrl } from '../../api/client.js'
import { getRecording, getScorecard } from '../../api/interviews.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import EvidenceList from '../../components/ui/EvidenceList.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import ScoreRing from '../../components/ui/ScoreRing.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { DIMENSIONS, dateTime, roundLabel } from '../../config/interviews.js'

function Section({ title, children }) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-3 font-semibold text-slate-900">{title}</h2>
      {children}
    </section>
  )
}

// /app/interviews/:id/scorecard — AI recommends with reasons and evidence; people decide.
export default function ScorecardPage() {
  const { id } = useParams()
  const { can } = useAuth()
  const { notify } = useToast()
  const { data, loading, error, reload } = useAsync(() => getScorecard(id), [id])
  const [playing, setPlaying] = useState(null) // { id, url }
  const [opening, setOpening] = useState(null)

  const play = async (rec) => {
    setOpening(rec.id)
    try {
      const r = await getRecording(rec.id)
      setPlaying({ id: rec.id, url: absoluteUrl(r.url) })
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setOpening(null)
    }
  }

  if (loading) return <Spinner label="Loading scorecard" />
  if (error) return <ErrorState error={error} onRetry={reload} />
  const { interview: itv, questions, transcript, recordings } = data
  // the API sends decimals as strings ("97.50"); make them numbers once here
  const card = data.scorecard && {
    ...data.scorecard,
    total: Number(data.scorecard.total),
    ...Object.fromEntries(DIMENSIONS.map((d) => [d.key, data.scorecard[d.key] == null ? null : Number(data.scorecard[d.key])])),
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={`Scorecard: ${itv.candidate_name}`}
        subtitle={<>{roundLabel(itv.round)} · {itv.job_title} · {dateTime(itv.started_at || itv.scheduled_at)} · <Link to={`/app/candidates/${itv.candidate}`} className="text-indigo-700 hover:underline">Candidate profile</Link></>}
      />
      {!card ? (
        <EmptyState icon="bi-hourglass-split" title="No scorecard yet" text="It is written when the interview finishes." />
      ) : (
        <Section title="Result">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
            <div className="flex items-center gap-3">
              <ScoreRing score={card.total} label="Total" />
              <Badge tone={card.result === 'pass' ? 'green' : 'red'}>{card.result === 'pass' ? 'Pass' : 'Fail'}</Badge>
            </div>
            <div className="flex-1">
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {DIMENSIONS.map((d) => (
                  <div key={d.key}>
                    <div className="flex justify-between text-xs text-slate-600">
                      <span>{d.label} <span className="text-slate-400">({card.weights?.[d.key] ?? '–'}%)</span></span>
                      <span>{card[d.key] != null ? Math.round(card[d.key]) : '–'} / 100</span>
                    </div>
                    <div className="mt-1 h-2 rounded-full bg-slate-100">
                      <div className="h-2 rounded-full bg-indigo-500" style={{ width: `${Math.min(100, card[d.key] || 0)}%` }} />
                    </div>
                  </div>
                ))}
              </div>
              {card.summary && <p className="mt-3 text-sm text-slate-700">{card.summary}</p>}
            </div>
          </div>
          <div className="mt-4"><EvidenceList items={card.evidence} /></div>
          <p className="mt-3 text-xs text-slate-500">The AI recommends; the hiring decision is made by a person.</p>
        </Section>
      )}

      <Section title={`Questions and answers (${questions.length})`}>
        {questions.length === 0 && <p className="text-sm text-slate-500">No questions yet.</p>}
        <ol className="flex flex-col gap-4">
          {questions.map((q, i) => (
            <li key={q.id} className={`rounded-md border border-slate-100 p-3 ${q.parent ? 'ml-4 border-l-4 border-l-indigo-200' : ''}`}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <p className="font-medium text-slate-900">{q.parent ? 'Follow-up: ' : `Q${i + 1}. `}{q.text}</p>
                {q.score != null && <Badge tone={q.score >= 60 ? 'green' : q.score >= 40 ? 'amber' : 'red'}>{Math.round(q.score)}</Badge>}
              </div>
              <p className="mt-2 text-sm whitespace-pre-line text-slate-700">{q.transcript ?? <span className="text-slate-400">Not answered</span>}</p>
              {q.reason && <p className="mt-2 text-sm text-slate-600"><span className="font-medium">Why:</span> {q.reason}</p>}
              {q.score != null && <div className="mt-2"><EvidenceList items={q.evidence} /></div>}
            </li>
          ))}
        </ol>
      </Section>

      {can('recordings.read') && (
        <Section title="Recording">
          {recordings.length === 0 ? (
            <p className="text-sm text-slate-500">No recording (not consented, or deleted after the retention period).</p>
          ) : (
            <ul className="flex flex-col gap-3">
              {recordings.map((r) => (
                <li key={r.id} className="flex flex-col gap-2">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                    <span>{Math.round(r.duration_s / 60)} min · deleted after {new Date(r.delete_after).toLocaleDateString('en-IN')}</span>
                    {playing?.id !== r.id && <Button variant="secondary" icon="bi-play-circle" busy={opening === r.id} onClick={() => play(r)}>Play</Button>}
                  </div>
                  {playing?.id === r.id && (
                    <>
                      <video src={playing.url} controls className="w-full rounded-md bg-black" aria-label="Interview recording" />
                      <p className="text-xs text-slate-500">Your view is recorded in the audit log. The link expires in 5 minutes.</p>
                    </>
                  )}
                </li>
              ))}
            </ul>
          )}
          {transcript && (
            <details className="mt-4">
              <summary className="cursor-pointer text-sm font-medium text-indigo-700">Full transcript ({transcript.language})</summary>
              <p className="mt-2 text-sm whitespace-pre-line text-slate-700">{transcript.text}</p>
            </details>
          )}
        </Section>
      )}
    </div>
  )
}
