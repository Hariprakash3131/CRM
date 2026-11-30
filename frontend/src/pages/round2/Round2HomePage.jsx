import { useState } from 'react'
import { Link, useOutletContext, useParams } from 'react-router-dom'
import { startRound2 } from '../../api/round2.js'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import ConfirmDialog from '../../components/ui/ConfirmDialog.jsx'
import { kindLabel, taskPath } from '../../config/round2.js'

// /portal/round2/:id — instructions and start; then the task list and finish.
export default function Round2HomePage() {
  const { id } = useParams()
  const { test, setTest, finish } = useOutletContext()
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [confirm, setConfirm] = useState(false)

  if (test.status === 'submitted' || test.status === 'expired') {
    return (
      <div role="status" className="flex flex-col items-center gap-3 rounded-lg border border-slate-200 bg-white p-6 text-center">
        <i className="bi bi-check-circle text-4xl text-emerald-600" aria-hidden="true" />
        <h1 className="text-xl font-semibold text-slate-900">{test.status === 'expired' ? 'Time is over' : 'Test submitted'}</h1>
        <p className="text-sm text-slate-600">Your answers are saved. The hiring team reviews the results and emails you the next steps.</p>
        <Link to="/portal/round2" className="text-sm text-indigo-700 underline">Back to my tests</Link>
      </div>
    )
  }

  if (test.status === 'not_started') {
    const start = async () => {
      setBusy(true)
      setMessage('')
      try {
        setTest(await startRound2(id))
      } catch (err) {
        setMessage(err.message)
      } finally {
        setBusy(false)
      }
    }
    return (
      <section className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
        <h1 className="text-lg font-semibold text-slate-900">Before you start</h1>
        <ul className="list-disc pl-5 text-sm text-slate-700">
          <li>You have {test.duration_min} minutes from the moment you press Start. The timer keeps running if you close the page.</li>
          <li>Coding tasks run in the browser. <b>Run</b> tries your code on the examples; <b>Submit</b> scores it on all test cases, including hidden ones.</li>
          <li>Written and project tasks are scored against a checklist by the AI and reviewed by a person.</li>
          <li>Copy, paste and switching tabs are recorded. Code that matches other candidates' code is flagged for review.</li>
          <li>Use a laptop or desktop computer for the coding tasks.</li>
        </ul>
        {message && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{message}</p>}
        <Button className="self-start" icon="bi-play-fill" busy={busy} onClick={start}>Start the test</Button>
      </section>
    )
  }

  const submitted = test.last_submit || {}
  return (
    <>
      <ul className="flex flex-col gap-3">
        {test.tasks.map((t) => {
          const last = submitted[t.id]
          return (
            <li key={t.id}>
              <Link to={taskPath(id, t)} className="flex flex-col gap-1 rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-400 sm:flex-row sm:items-center sm:justify-between">
                <span>
                  <span className="block font-medium text-slate-900">{t.order}. {t.title}</span>
                  <span className="text-xs text-slate-500">{kindLabel(t.kind)} · {t.max_score} points</span>
                </span>
                {last ? <Badge tone="green">Submitted{last.score != null ? ` · ${last.score}` : ''}</Badge> : <Badge>Not submitted</Badge>}
              </Link>
            </li>
          )
        })}
      </ul>
      <Button variant="danger" className="self-start" onClick={() => setConfirm(true)}>Finish the test</Button>
      <ConfirmDialog open={confirm} title="Finish the test?" confirmLabel="Finish"
        text={`You submitted ${Object.keys(submitted).length} of ${test.tasks.length} tasks. Tasks you did not submit score zero.`}
        onConfirm={() => { setConfirm(false); finish().catch((err) => setMessage(err.message)) }} onClose={() => setConfirm(false)} />
      {message && <p role="alert" className="text-sm text-red-700">{message}</p>}
    </>
  )
}
