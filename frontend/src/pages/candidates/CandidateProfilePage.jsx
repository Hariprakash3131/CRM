import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  addToTalentPool, changeStatus, getCandidate, getScreening, getTimeline, overrideScreening, rescreen,
} from '../../api/candidates.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import MatchCard from '../../components/candidates/MatchCard.jsx'
import OverrideDialog from '../../components/candidates/OverrideDialog.jsx'
import StatusChangeDialog from '../../components/candidates/StatusChangeDialog.jsx'
import TalentPoolDialog from '../../components/candidates/TalentPoolDialog.jsx'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import Timeline from '../../components/ui/Timeline.jsx'
import { MANUAL_STATUSES, OVERRIDABLE, SCREENABLE, rupees, shortDate, years } from '../../config/candidates.js'

function Section({ title, children, action }) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="font-semibold text-slate-900">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  )
}

function Fact({ label, children }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="text-sm break-words text-slate-800">{children ?? '–'}</dd>
    </div>
  )
}

function TimelineSection({ id }) {
  const [pages, setPages] = useState(1)
  const { data, loading, error, reload } = useAsync(() => getTimeline(id, { page_size: 10 * pages }), [id, pages])
  return (
    <Section title="Timeline">
      {loading && !data && <Spinner label="Loading timeline" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <p className="text-sm text-slate-500">No events yet.</p>}
      {data && data.results.length > 0 && <Timeline events={data.results} />}
      {data && data.count > data.results.length && (
        <Button variant="ghost" className="mt-3" busy={loading} onClick={() => setPages((p) => p + 1)}>Show older events</Button>
      )}
    </Section>
  )
}

export default function CandidateProfilePage() {
  const { id } = useParams()
  const { can } = useAuth()
  const { notify } = useToast()
  const cand = useAsync(() => getCandidate(id), [id])
  const canScreen = can('screening.read')
  const screening = useAsync(() => (canScreen ? getScreening(id) : Promise.resolve(null)), [id, canScreen])
  const [dialog, setDialog] = useState(null) // { kind, app?, result? }
  const [busy, setBusy] = useState(false)
  const [fieldError, setFieldError] = useState(null)

  const act = async (fn, okText, reloadAll = true) => {
    setBusy(true)
    setFieldError(null)
    try {
      await fn()
      notify(okText)
      setDialog(null)
      if (reloadAll) {
        cand.reload()
        screening.reload()
      }
    } catch (err) {
      setFieldError(err.fields?.reason || null)
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  if (cand.loading) return <Spinner label="Loading candidate" />
  if (cand.error) return <ErrorState error={cand.error} onRetry={cand.reload} />
  const c = cand.data
  const apps = c.applications || []
  const statusOf = Object.fromEntries(apps.map((a) => [a.id, a.status]))

  return (
    <div className="flex flex-col gap-4">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <h1 className="flex items-center gap-2 text-xl font-semibold break-words text-slate-900 sm:text-2xl">
            {c.blind && <i className="bi bi-eye-slash text-slate-400" aria-hidden="true" />}
            {c.full_name}
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            {[c.current_title, c.current_company, c.location].filter(Boolean).join(' · ') || 'No title yet'}
          </p>
          {c.blind ? (
            <p className="mt-1 text-xs text-slate-500">Blind screening: name and contact details stay hidden until the candidate is shortlisted.</p>
          ) : (
            <p className="mt-1 flex flex-wrap gap-x-4 text-sm text-slate-600">
              {c.email && <span><i className="bi bi-envelope mr-1" aria-hidden="true" />{c.email}</span>}
              {c.phone && <span><i className="bi bi-telephone mr-1" aria-hidden="true" />{c.phone}</span>}
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {c.in_talent_pool ? (
            <Badge tone="blue">In talent pool</Badge>
          ) : (
            can('candidates.create') && (
              <Button variant="secondary" icon="bi-collection" onClick={() => setDialog({ kind: 'pool' })}>Add to talent pool</Button>
            )
          )}
        </div>
      </header>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="flex flex-col gap-4 lg:col-span-2">
          <Section title="Applications">
            {apps.length === 0 && <p className="text-sm text-slate-500">No applications.</p>}
            <ul className="flex flex-col divide-y divide-slate-100">
              {apps.map((a) => (
                <li key={a.id} className="flex flex-col gap-2 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <Link to={`/app/jobs/${a.job}`} className="font-medium break-words text-indigo-700 hover:underline">{a.job_title}</Link>
                    <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-slate-600">
                      <StatusBadge status={a.status} />
                      <span>Applied {shortDate(a.applied_at)}</span>
                      {a.score != null && <span>· Match {Math.round(a.score)}%</span>}
                      {a.duplicate_match && <Badge tone="amber">Duplicate: {a.duplicate_match.replace(/_/g, ' ')}</Badge>}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {can('screening.override') && SCREENABLE.includes(a.status) && (
                      <Button variant="secondary" icon="bi-arrow-repeat" disabled={busy}
                        onClick={() => act(() => rescreen(c.id, a.id), 'Screening queued; refresh in a moment', false)}>
                        Screen again
                      </Button>
                    )}
                    {can('interviews.approve') && (
                      <Link to={`/app/hr-interview/${a.id}`} className="inline-flex min-h-10 items-center rounded-md border border-slate-300 px-3 text-sm">HR stage</Link>
                    )}
                    {can('candidates.update') && !['rejected', 'withdrawn', 'joined'].includes(a.status) && (
                      <Button variant="secondary" onClick={() => setDialog({ kind: 'status', app: a })}>Change status</Button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </Section>

          {canScreen && (
            <Section title="AI match">
              {screening.loading && <Spinner label="Loading AI results" />}
              {screening.error && <ErrorState error={screening.error} onRetry={screening.reload} />}
              {screening.data && screening.data.results.length === 0 && (
                <EmptyState icon="bi-robot" title="Not screened yet" text="Screening runs after the CV is parsed." />
              )}
              <div className="flex flex-col gap-3">
                {screening.data?.results.map((r) => (
                  <MatchCard
                    key={r.id}
                    result={r}
                    canOverride={can('screening.override') && OVERRIDABLE.includes(statusOf[r.application])}
                    onOverride={(result) => { setFieldError(null); setDialog({ kind: 'override', result }) }}
                  />
                ))}
              </div>
            </Section>
          )}

          <Section title="Experience and education">
            {c.experience?.length > 0 && (
              <ul className="mb-4 flex flex-col gap-2">
                {c.experience.map((e) => (
                  <li key={e.id} className="text-sm">
                    <p className="font-medium text-slate-800">{e.title} · {e.company_name}</p>
                    <p className="text-slate-500">{shortDate(e.start_date)} – {e.is_current ? 'Present' : shortDate(e.end_date)}</p>
                  </li>
                ))}
              </ul>
            )}
            {c.education?.length > 0 && (
              <ul className="flex flex-col gap-2">
                {c.education.map((e) => (
                  <li key={e.id} className="text-sm">
                    <p className="font-medium text-slate-800">{e.degree}{e.field_of_study ? `, ${e.field_of_study}` : ''}</p>
                    <p className="text-slate-500">{e.institution || 'Institution hidden'} · {e.start_year || '?'}–{e.end_year || '?'}{e.grade ? ` · ${e.grade}` : ''}</p>
                  </li>
                ))}
              </ul>
            )}
            {!c.experience?.length && !c.education?.length && <p className="text-sm text-slate-500">Not parsed yet.</p>}
            {c.projects?.length > 0 && (
              <>
                <h3 className="mt-4 mb-2 text-sm font-semibold text-slate-900">Projects</h3>
                <ul className="flex flex-col gap-2 text-sm">
                  {c.projects.map((p) => (
                    <li key={p.id}><span className="font-medium">{p.title}</span>{p.tech ? ` · ${p.tech}` : ''}<p className="text-slate-600">{p.description}</p></li>
                  ))}
                </ul>
              </>
            )}
          </Section>
        </div>

        <div className="flex flex-col gap-4">
          <Section title="Profile">
            <dl className="grid grid-cols-2 gap-3">
              <Fact label="Experience">{years(c.total_exp_months)}</Fact>
              <Fact label="Qualification">{c.highest_qualification || '–'}</Fact>
              <Fact label="Current CTC">{rupees(c.current_ctc)}</Fact>
              <Fact label="Expected CTC">{rupees(c.expected_ctc)}</Fact>
              <Fact label="Notice">{c.notice_days != null ? `${c.notice_days} days` : '–'}</Fact>
              <Fact label="Source">{c.source_code || '–'}</Fact>
              <Fact label="Availability">{c.availability || '–'}</Fact>
            </dl>
            <h3 className="mt-4 mb-2 text-sm font-semibold text-slate-900">Skills</h3>
            <div className="flex flex-wrap gap-2">
              {(c.skill_rows || []).map((s) => (
                <span key={s.id} className="rounded-full bg-indigo-50 px-3 py-1 text-xs text-indigo-800">
                  {s.name}{s.years ? ` · ${+s.years} y` : ''}
                </span>
              ))}
              {!c.skill_rows?.length && <span className="text-sm text-slate-500">None yet</span>}
            </div>
            {c.files?.length > 0 && (
              <>
                <h3 className="mt-4 mb-2 text-sm font-semibold text-slate-900">Files</h3>
                <ul className="flex flex-col gap-1 text-sm">
                  {c.files.map((f) => (
                    <li key={f.id} className="flex items-center justify-between gap-2">
                      <span className="truncate"><i className="bi bi-file-earmark-text mr-1" aria-hidden="true" />{f.original_name}</span>
                      <StatusBadge status={f.parse_status} />
                    </li>
                  ))}
                </ul>
              </>
            )}
          </Section>
          <TimelineSection id={c.id} />
        </div>
      </div>

      {dialog?.kind === 'status' && (
        <StatusChangeDialog
          title={`Change status: ${dialog.app.job_title}`}
          busy={busy}
          error={fieldError}
          onClose={() => setDialog(null)}
          onConfirm={(status, reason) =>
            act(() => changeStatus(c.id, dialog.app.id, status, reason), `${MANUAL_STATUSES.find((s) => s.value === status)?.label} saved`)}
        />
      )}
      {dialog?.kind === 'override' && (
        <OverrideDialog
          result={dialog.result}
          busy={busy}
          error={fieldError}
          onClose={() => setDialog(null)}
          onConfirm={(decision, reason) => act(() => overrideScreening(dialog.result.id, decision, reason), 'AI decision overridden')}
        />
      )}
      {dialog?.kind === 'pool' && (
        <TalentPoolDialog
          name={c.full_name}
          busy={busy}
          onClose={() => setDialog(null)}
          onConfirm={(tags, note) => act(() => addToTalentPool(c.id, tags, note), 'Added to talent pool')}
        />
      )}
    </div>
  )
}
