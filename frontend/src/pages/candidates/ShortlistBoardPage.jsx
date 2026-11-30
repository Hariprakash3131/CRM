import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { changeStatus, getScreening, overrideScreening } from '../../api/candidates.js'
import { getJob, listApplications } from '../../api/jobs.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import BoardCard from '../../components/candidates/BoardCard.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import ReasonDialog from '../../components/ui/ReasonDialog.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { BOARD_COLUMNS, OVERRIDABLE } from '../../config/candidates.js'

const PAGE = 100 // API maximum
const CLOSED = ['rejected', 'withdrawn', 'joined', 'offer_declined', 'no_show']

// Stages of one job. Later stages move by themselves (tests, interviews); a person can
// shortlist (AI override), put on hold or reject — always with a reason.
export default function ShortlistBoardPage() {
  const { id } = useParams()
  const { can } = useAuth()
  const { notify } = useToast()
  const job = useAsync(() => getJob(id), [id])
  const apps = useAsync(() => listApplications({ job: id, page_size: PAGE }), [id])
  const [moving, setMoving] = useState(null) // { app, col }
  const [over, setOver] = useState(null)
  const [busy, setBusy] = useState(false)

  // Which columns a card may go to; mirrors the server rules, which still decide.
  const targetsFor = (app) =>
    BOARD_COLUMNS.filter((col) => {
      if (!col.drop || col.statuses.includes(app.status)) return false
      if (col.drop.override) return can('screening.override') && OVERRIDABLE.includes(app.status)
      return can('candidates.update') && !CLOSED.includes(app.status)
    })

  const move = async (reason) => {
    const { app, col } = moving
    setBusy(true)
    try {
      if (col.drop.override) {
        const results = await getScreening(app.candidate, { job: id })
        const latest = results.results[0]
        if (!latest) throw new Error('This candidate has no AI screening result yet.')
        await overrideScreening(latest.id, col.drop.override, reason)
      } else {
        await changeStatus(app.candidate, app.id, col.drop.status, reason)
      }
      notify(`${app.candidate_name} moved to ${col.label}`)
      setMoving(null)
      apps.reload()
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  if (job.loading || apps.loading) return <Spinner label="Loading board" />
  if (job.error || apps.error) return <ErrorState error={job.error || apps.error} onRetry={() => { job.reload(); apps.reload() }} />

  const rows = apps.data.results
  return (
    <>
      <PageHeader
        title={`Board: ${job.data.title}`}
        subtitle={<>Drag a card to Shortlisted, On hold or Rejected, or use its Move menu. <Link to={`/app/jobs/${id}`} className="text-indigo-700 hover:underline">Job details</Link></>}
      />
      {apps.data.count > rows.length && (
        <p className="mb-3 text-sm text-amber-700">Showing the newest {rows.length} of {apps.data.count} applications.</p>
      )}
      <div className="-mx-3 flex snap-x gap-3 overflow-x-auto px-3 pb-4 sm:mx-0 sm:px-0">
        {BOARD_COLUMNS.map((col) => {
          const cards = rows.filter((a) => col.statuses.includes(a.status))
          const droppable = Boolean(col.drop)
          return (
            <section
              key={col.key}
              aria-label={col.label}
              onDragOver={droppable ? (e) => { e.preventDefault(); setOver(col.key) } : undefined}
              onDragLeave={droppable ? () => setOver(null) : undefined}
              onDrop={droppable ? (e) => {
                e.preventDefault()
                setOver(null)
                const app = rows.find((a) => String(a.id) === e.dataTransfer.getData('text/plain'))
                if (!app) return
                if (targetsFor(app).includes(col)) setMoving({ app, col })
                else notify(`${app.candidate_name} cannot move to ${col.label} from here.`, 'error')
              } : undefined}
              className={`flex w-64 shrink-0 snap-start flex-col rounded-lg p-2 sm:w-60 ${over === col.key ? 'bg-indigo-100 ring-2 ring-indigo-400' : 'bg-slate-100'}`}
            >
              <h2 className="flex items-center justify-between px-1 pb-2 text-sm font-semibold text-slate-700">
                {col.label}
                <span className="rounded-full bg-white px-2 text-xs text-slate-500">{cards.length}</span>
              </h2>
              <ul className="flex min-h-16 flex-col gap-2">
                {cards.map((a) => <BoardCard key={a.id} app={a} targets={targetsFor(a)} onMove={(app, c) => setMoving({ app, col: c })} />)}
              </ul>
            </section>
          )
        })}
      </div>
      {moving && (
        <ReasonDialog
          open
          title={`Move ${moving.app.candidate_name} to ${moving.col.label}?`}
          text={moving.col.drop.override ? 'This overrides the AI screening decision and is written to the audit log.' : 'The reason is kept in the candidate history.'}
          confirmLabel="Move"
          busy={busy}
          onConfirm={move}
          onClose={() => setMoving(null)}
        />
      )}
    </>
  )
}
