import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { openTest, saveAnswer, submitTest } from '../../api/aptitude.js'
import useAsync from '../../hooks/useAsync.js'
import MediaPermissionCheck from '../../components/proctoring/MediaPermissionCheck.jsx'
import QuestionView from '../../components/proctoring/QuestionView.jsx'
import VideoPreview from '../../components/proctoring/VideoPreview.jsx'
import Button from '../../components/ui/Button.jsx'
import ConfirmDialog from '../../components/ui/ConfirmDialog.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import Modal from '../../components/ui/Modal.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import Timer from '../../components/ui/Timer.jsx'
import { VIOLATION_TEXT } from '../../config/proctoring.js'
import { isFullscreen, isLive } from '../../proctoring/media.js'
import useProctoring from '../../proctoring/useProctoring.js'
import useTestSession from '../../proctoring/useTestSession.js'

const ENDED = {
  submitted: { icon: 'bi-check-circle', title: 'Test submitted', text: 'Thank you. Your answers are saved. We will email you the next steps.' },
  expired: { icon: 'bi-hourglass-bottom', title: 'Time is over', text: 'Your answers so far are saved. We will email you the next steps.' },
  frozen: { icon: 'bi-snow', title: 'Test stopped', text: 'The test stopped after a third rule break. A recruiter will look at it before any decision and contact you.' },
  terminated: { icon: 'bi-x-octagon', title: 'Test ended', text: 'The test was ended after a third rule break. A recruiter will contact you.' },
}

// /portal/tests/:token/run — the server owns the timer deadline, strikes and freeze.
export default function TestRunPage() {
  const { token, camStream, screenStream, setStreams, clearStreams } = useTestSession()
  const { data, loading, error, reload } = useAsync(() => openTest(token), [token])
  const [status, setStatus] = useState(null)
  const [answers, setAnswers] = useState({})
  const [index, setIndex] = useState(0)
  const [warning, setWarning] = useState(null)
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const [devices, setDevices] = useState({})
  const camVideo = useRef(null)
  const screenVideo = useRef(null)
  const shownAt = useRef(Date.now())

  useEffect(() => {
    if (data) setStatus(data.status)
  }, [data])
  useEffect(() => {
    shownAt.current = Date.now()
  }, [index])
  // hidden <video> of the shared screen, used for screenshot evidence
  useEffect(() => {
    if (screenVideo.current) screenVideo.current.srcObject = screenStream || null
  }, [screenStream, status])

  const live = status === 'in_progress'
  const ready = live && isLive(camStream) && isLive(screenStream) && devices.fullscreen && isFullscreen()
  const finish = useCallback((next) => {
    setStatus(next)
    clearStreams()
    if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {})
  }, [clearStreams])

  useProctoring({
    active: ready,
    attemptId: data?.attempt_id,
    token,
    camStream,
    screenStream,
    camVideo,
    screenVideo,
    onResult: (r) => {
      if (r.status === 'frozen' || r.status === 'terminated') finish(r.status)
      else setWarning(r)
    },
    onError: (err) => setNote(err.message),
  })

  const submit = useCallback(async () => {
    setBusy(true)
    try {
      const res = await submitTest(data.attempt_id, token)
      finish(res.status)
    } catch (err) {
      setNote(err.message)
    } finally {
      setBusy(false)
      setConfirm(false)
    }
  }, [data, token, finish])

  const answer = async (q, value) => {
    setAnswers((a) => ({ ...a, [q.id]: value }))
    try {
      await saveAnswer(data.attempt_id, token, q.id, value, Date.now() - shownAt.current)
      setNote('')
    } catch (err) {
      if (err.code === 'test_frozen' || err.code === 'test_terminated' || err.code === 'time_over') reload()
      else setNote(`Answer not saved: ${err.message}`)
    }
  }

  if (loading) return <Spinner label="Loading your test" />
  if (error) return <div className="w-full max-w-lg"><ErrorState error={error} onRetry={reload} /></div>
  if (ENDED[status]) {
    const e = ENDED[status]
    return (
      <div role="status" className="flex w-full max-w-lg flex-col items-center gap-3 rounded-lg border border-slate-200 bg-white p-6 text-center">
        <i className={`bi ${e.icon} text-4xl text-indigo-600`} aria-hidden="true" />
        <h1 className="text-xl font-semibold text-slate-900">{e.title}</h1>
        <p className="text-sm text-slate-600">{e.text}</p>
      </div>
    )
  }
  if (!live) {
    return (
      <div className="w-full max-w-lg rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-700">
        The test has not started yet. <Link to=".." relative="path" className="text-indigo-700 underline">Go to the checks</Link>
      </div>
    )
  }

  const questions = data.questions
  const q = questions[index]
  const isAnswered = (item) => (answers[item.id] !== undefined ? answers[item.id] !== null && !(Array.isArray(answers[item.id]) && !answers[item.id].length) : item.answered)
  const done = questions.filter(isAnswered).length

  return (
    <div className="flex w-full max-w-4xl flex-col gap-4">
      <header className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-3">
        <div className="min-w-0">
          <h1 className="truncate font-semibold text-slate-900">{data.test}</h1>
          <p className="text-xs text-slate-500">{done} of {questions.length} answered</p>
        </div>
        <Timer seconds={data.seconds_left} onExpire={submit} />
      </header>

      {!ready && (
        <section className="rounded-lg border border-amber-300 bg-amber-50 p-4">
          <h2 className="mb-2 font-semibold text-amber-900">Turn your camera, screen share and full screen back on</h2>
          <p className="mb-3 text-sm text-amber-900">The timer keeps running on the server.</p>
          <MediaPermissionCheck camStream={camStream} screenStream={screenStream} onStreams={setStreams} onChange={setDevices} />
        </section>
      )}

      <div className={`grid grid-cols-1 gap-4 md:grid-cols-[1fr_200px] ${ready ? '' : 'pointer-events-none opacity-40'}`} aria-hidden={!ready}>
        <section className="rounded-lg border border-slate-200 bg-white p-4">
          {q && <QuestionView key={q.id} question={q} value={answers[q.id]} onChange={(v) => answer(q, v)} disabled={!ready} />}
          <div className="mt-6 flex flex-wrap justify-between gap-2">
            <Button variant="secondary" icon="bi-chevron-left" disabled={index === 0} onClick={() => setIndex((i) => i - 1)}>Previous</Button>
            {index < questions.length - 1 ? (
              <Button onClick={() => setIndex((i) => i + 1)}>Next <i className="bi bi-chevron-right" aria-hidden="true" /></Button>
            ) : (
              <Button variant="danger" onClick={() => setConfirm(true)}>Submit test</Button>
            )}
          </div>
          {note && <p role="alert" className="mt-3 text-sm text-red-700">{note}</p>}
        </section>
        <aside className="flex flex-col gap-3">
          <VideoPreview ref={camVideo} stream={camStream} label="You" className="aspect-video w-full" />
          <nav aria-label="Questions" className="grid grid-cols-6 gap-1 md:grid-cols-5">
            {questions.map((item, i) => (
              <button key={item.id} type="button" onClick={() => setIndex(i)} aria-label={`Question ${item.order}${isAnswered(item) ? ', answered' : ''}`}
                className={`h-9 rounded text-xs font-medium ${i === index ? 'ring-2 ring-indigo-500' : ''} ${isAnswered(item) ? 'bg-indigo-600 text-white' : 'bg-slate-100 text-slate-700'}`}>
                {item.order}
              </button>
            ))}
          </nav>
          <Button variant="secondary" onClick={() => setConfirm(true)}>Submit test</Button>
        </aside>
      </div>
      <video ref={screenVideo} autoPlay muted playsInline className="hidden" aria-hidden="true" />

      {warning && (
        <Modal open title={warning.action === 'final_warning' ? 'Final warning' : 'Warning'} onClose={() => setWarning(null)}
          footer={<Button onClick={() => setWarning(null)}>I understand</Button>}>
          <p className="text-sm text-slate-700">{VIOLATION_TEXT[warning.kind] || 'A test rule was broken.'}</p>
          <p className="mt-2 text-sm font-medium text-slate-900">
            {warning.action === 'final_warning'
              ? 'This is your final warning. One more and the test stops for review.'
              : `Warning ${warning.strikes} of 3. Please follow the test rules.`}
          </p>
        </Modal>
      )}
      <ConfirmDialog open={confirm} title="Submit the test?" busy={busy}
        text={`You answered ${done} of ${questions.length} questions. You cannot change answers after submitting.`}
        confirmLabel="Submit" onConfirm={submit} onClose={() => setConfirm(false)} />
    </div>
  )
}

