import Badge from '../ui/Badge.jsx'
import Button from '../ui/Button.jsx'
import EvidenceList from '../ui/EvidenceList.jsx'
import ScoreRing from '../ui/ScoreRing.jsx'
import { RECOMMENDATION } from '../../config/hiring.js'

const ROUND_LABELS = {
  screening_score: 'CV match',
  aptitude_percent: 'Aptitude',
  integrity_score: 'Integrity',
  round1_score: 'Round 1 (AI interview)',
  round2_percent: 'Round 2',
}

// Hire Confidence: an AI summary of all rounds with a reason and evidence. It advises; HR decides.
export default function HireConfidenceCard({ report, refreshing, onRefresh }) {
  const rec = report.recommendation ? RECOMMENDATION[report.recommendation] || { label: report.recommendation, tone: 'gray' } : null
  const rounds = Object.entries(report.rounds || {}).filter(([k]) => ROUND_LABELS[k])
  return (
    <section className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <ScoreRing score={report.score} label="Hire Confidence" />
          <div className="flex flex-col items-start gap-1">
            {rec && <Badge tone={rec.tone}>{rec.label}</Badge>}
            <span className="text-xs text-slate-500">AI recommendation · {new Date(report.created_at).toLocaleDateString('en-IN')}</span>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {report.pdf_url && <a href={report.pdf_url} target="_blank" rel="noreferrer" className="inline-flex min-h-10 items-center gap-2 rounded-md border border-slate-300 px-3 text-sm"><i className="bi bi-filetype-pdf" aria-hidden="true" />PDF</a>}
          {onRefresh && <Button variant="secondary" icon="bi-arrow-repeat" busy={refreshing} onClick={onRefresh}>Recalculate</Button>}
        </div>
      </div>
      {rounds.length > 0 && (
        <dl className="grid grid-cols-2 gap-2 sm:grid-cols-5">
          {rounds.map(([k, v]) => (
            <div key={k} className="rounded-md bg-slate-50 p-2">
              <dt className="text-xs text-slate-500">{ROUND_LABELS[k]}</dt>
              <dd className="font-semibold text-slate-900">{Math.round(Number(v))}</dd>
            </div>
          ))}
          {report.rounds?.integrity_review === 'pending' && <p className="col-span-2 text-xs text-amber-700">Integrity review still pending.</p>}
        </dl>
      )}
      {report.summary && <p className="text-sm text-slate-700">{report.summary}</p>}
      <div className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
        {report.strengths?.length > 0 && <div><p className="font-medium text-emerald-700">Strengths</p><ul className="list-disc pl-5">{report.strengths.map((x) => <li key={x}>{x}</li>)}</ul></div>}
        {report.risks?.length > 0 && <div><p className="font-medium text-red-700">Risks</p><ul className="list-disc pl-5">{report.risks.map((x) => <li key={x}>{x}</li>)}</ul></div>}
      </div>
      <EvidenceList items={report.evidence} />
      <p className="text-xs text-slate-500">The AI recommends; the hiring decision is yours and needs a written reason.</p>
    </section>
  )
}
