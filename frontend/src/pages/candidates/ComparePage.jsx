import { Link, useSearchParams } from 'react-router-dom'
import { compareCandidates } from '../../api/candidates.js'
import useAsync from '../../hooks/useAsync.js'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import EvidenceList from '../../components/ui/EvidenceList.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import ScoreRing from '../../components/ui/ScoreRing.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { statusLabel } from '../../components/ui/StatusBadge.jsx'
import { years } from '../../config/candidates.js'

// Side by side on desktop, stacked cards on phones. Sorted by match score (server does it).
export default function ComparePage() {
  const [params] = useSearchParams()
  const ids = (params.get('ids') || '').split(',').map((x) => x.trim()).filter(Boolean)
  const job = params.get('job') || undefined
  const enough = ids.length >= 2
  const { data, loading, error, reload } = useAsync(
    () => (enough ? compareCandidates(ids, job) : Promise.resolve([])),
    [ids.join(','), job],
  )

  return (
    <>
      <PageHeader title="Compare candidates" subtitle="Best match first. AI scores are a recommendation; you decide." />
      {!enough && (
        <EmptyState icon="bi-layout-three-columns" title="Pick 2 to 4 candidates" text="Tick candidates in the candidate list, then press Compare."
          action={<Link to="/app/candidates" className="text-sm text-indigo-700 hover:underline">Go to candidates</Link>} />
      )}
      {enough && loading && <Spinner label="Loading comparison" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.length > 0 && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
          {data.map(({ candidate: c, screening: s }) => (
            <article key={c.id} className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
              <header className="flex items-start gap-3">
                <ScoreRing score={s?.score} size={60} />
                <div className="min-w-0">
                  <Link to={`/app/candidates/${c.id}`} className="font-semibold break-words text-indigo-700 hover:underline">{c.full_name}</Link>
                  <p className="text-sm text-slate-600">{c.current_title || '–'}</p>
                  {s && <p className="text-xs text-slate-500">{s.job_title} · {statusLabel(s.final_decision)}</p>}
                </div>
              </header>
              <dl className="grid grid-cols-2 gap-2 text-sm">
                <div><dt className="text-xs text-slate-500">Experience</dt><dd>{years(c.total_exp_months)}</dd></div>
                <div><dt className="text-xs text-slate-500">Notice</dt><dd>{c.notice_days != null ? `${c.notice_days} days` : '–'}</dd></div>
                <div className="col-span-2"><dt className="text-xs text-slate-500">Qualification</dt><dd>{c.highest_qualification || '–'}</dd></div>
              </dl>
              <div>
                <h3 className="mb-1 text-xs font-semibold tracking-wide text-slate-500 uppercase">Skills</h3>
                <p className="text-sm break-words">{(c.skills || []).join(', ') || '–'}</p>
              </div>
              {s ? (
                <>
                  {s.missing_skills?.length > 0 && <p className="text-sm"><span className="font-medium text-red-700">Missing:</span> {s.missing_skills.join(', ')}</p>}
                  <p className="text-sm text-slate-700">{s.reason}</p>
                  <EvidenceList items={s.evidence} />
                </>
              ) : (
                <p className="text-sm text-slate-500">Not screened yet.</p>
              )}
            </article>
          ))}
        </div>
      )}
    </>
  )
}
