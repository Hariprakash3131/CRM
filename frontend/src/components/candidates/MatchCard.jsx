import Badge from '../ui/Badge.jsx'
import Button from '../ui/Button.jsx'
import EvidenceList from '../ui/EvidenceList.jsx'
import ScoreRing from '../ui/ScoreRing.jsx'
import { statusLabel } from '../ui/StatusBadge.jsx'

const DECISION_TONE = { shortlisted: 'green', recruiter_review: 'amber', not_qualified: 'red' }
const PARTS = ['skills', 'experience', 'projects', 'qualification', 'other']

// AI match card: score, weighted breakdown, matched/missing skills, reason and evidence.
// The AI recommends; a person can override (button shown only with screening.override).
export default function MatchCard({ result, canOverride, onOverride }) {
  const overridden = result.final_decision !== result.decision
  return (
    <article className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-4">
      <header className="flex items-start gap-4">
        <ScoreRing score={result.score} />
        <div className="min-w-0 flex-1">
          <h3 className="font-semibold break-words text-slate-900">{result.job_title}</h3>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-sm">
            <Badge tone={DECISION_TONE[result.final_decision]}>{statusLabel(result.final_decision)}</Badge>
            {overridden && <span className="text-xs text-slate-500">AI said {statusLabel(result.decision)}</span>}
          </div>
          <p className="mt-2 text-sm break-words text-slate-700">{result.reason}</p>
        </div>
      </header>

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {PARTS.filter((k) => result.breakdown?.[k] != null).map((k) => {
          const max = result.weights?.[k] || 0
          const got = result.breakdown[k]
          return (
            <div key={k}>
              <div className="flex justify-between text-xs text-slate-600">
                <span className="capitalize">{k}</span>
                <span>{+got.toFixed(1)} / {max}</span>
              </div>
              <div className="mt-1 h-2 rounded-full bg-slate-100">
                <div className="h-2 rounded-full bg-indigo-500" style={{ width: `${max ? Math.min(100, (got / max) * 100) : 0}%` }} />
              </div>
            </div>
          )
        })}
      </div>

      <div className="flex flex-col gap-2 text-sm">
        {result.matched_skills?.length > 0 && (
          <p><span className="font-medium text-emerald-700">Matched:</span> {result.matched_skills.join(', ')}</p>
        )}
        {result.missing_skills?.length > 0 && (
          <p><span className="font-medium text-red-700">Missing:</span> {result.missing_skills.join(', ')}</p>
        )}
        {result.experience_gap_months > 0 && (
          <p className="text-amber-700">Experience gap: {Math.round(result.experience_gap_months)} months</p>
        )}
      </div>

      <EvidenceList items={result.evidence} />

      {overridden && result.override_reason && (
        <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-900">
          Overridden by {result.overridden_by_name}: {result.override_reason}
        </p>
      )}

      <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
        <span>Model {result.model || '–'} · prompt {result.prompt_version || '–'}</span>
        {canOverride && onOverride && (
          <Button variant="secondary" icon="bi-pencil-square" onClick={() => onOverride(result)}>Override</Button>
        )}
      </footer>
    </article>
  )
}
