import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { answerAI, finishAI, getAIState, startAI } from '../../api/interviews.js'
import useAsync from '../../hooks/useAsync.js'
import VideoPreview from '../../components/proctoring/VideoPreview.jsx'
import Button from '../../components/ui/Button.jsx'
import ConfirmDialog from '../../components/ui/ConfirmDialog.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import TextArea from '../../components/ui/TextArea.jsx'
import Timer from '../../components/ui/Timer.jsx'
import { startSessionRecording } from '../../interview/sessionRecorder.js'
import { canListen, listen, speak, stopSpeaking } from '../../interview/speech.js'
import { getCameraAndMic, isLive, stopStream } from '../../proctoring/media.js'

// /portal/ai-interview/:id — questions come from the job and the CV; each answer is scored by
// the AI with a reason, and a person makes the decision. Recording only after "I agree".
export default function AIInterviewPage() {
  const { id } = useParams()
  const { data, loading, error, reload } = useAsync(() => getAIState(id), [id])
  const [state, setState] = useState(null)
  const [stream, setStream] = useState(null)
  const [consent, setConsent] = useState(false)
  const [answering, setAnswering] = useState(false)
  const [text, setText] = useState('')
  const [interim, setInterim] = useState('')
  const [busy, setBusy] = useState('')
  const [message, setMessage] = useState('')
  const [ending, setEnding] = useState(false)
  const recorder = useRef(null)
  const stopListening = useRef(() => {})
  const answerStart = useRef(0)
  const s = state || data
  const question = s?.question

  useEffect(() => () => {
    stopListening.current()
    stopSpeaking()
    recorder.current?.cancel()
  }, [])
  useEffect(() => () => stopStream(stream), [stream])
  // read each new question aloud
  useEffect(() => {
    if (question?.text) speak(question.text)
  }, [question?.id, question?.text])

  const call = async (name, fn) => {
    setBusy(name)
    setMessage('')
    try {
      const next = await fn()
      setState(next)
      return next
    } catch (err) {
      setMessage(err.message)
      return null
    } finally {
      setBusy('')
    }
  }

  const camera = async () => {
    setMessage('')
    try {
      setStream(await getCameraAndMic())
    } catch (err) {
      setMessage(err.name === 'NotAllowedError' ? 'Allow the camera and microphone in the browser bar.' : err.message)
    }
  }

  const finish = useCallback(async () => {
    stopListening.current()
    stopSpeaking()
    setBusy('finish')
    try {
      let next = await getAIState(id)
      if (next.status === 'in_progress') next = await finishAI(id)
      setState(next)
      if (recorder.current) {
        setBusy('upload')
        await recorder.current.stopAndUpload(id).catch(() => setMessage('The recording could not be uploaded. Your answers are saved.'))
        recorder.current = null
      }
    } catch (err) {
      setMessage(err.message)
    } finally {
      setBusy('')
      stopStream(stream)
      setStream(null)
    }
  }, [id, stream])

  // start recording once the interview runs, recording is allowed and the camera is on
  useEffect(() => {
    if (s?.status === 'in_progress' && s.recording_allowed && isLive(stream) && !recorder.current) {
      recorder.current = startSessionRecording(stream)
    }
  }, [s?.status, s?.recording_allowed, stream])

  const startAnswer = () => {
    stopSpeaking()
    setText('')
    setInterim('')
    setAnswering(true)
    answerStart.current = Date.now()
    stopListening.current = listen((final, live) => { setText(final); setInterim(live) }, () => {})
  }
  const stopAnswer = () => {
    stopListening.current()
    stopListening.current = () => {}
    setAnswering(false)
    setInterim('')
  }
  const submit = async (transcript) => {
    stopAnswer()
    const duration = Math.round((Date.now() - (answerStart.current || Date.now())) / 1000)
    const next = await call('answer', () => answerAI(id, question.id, transcript, duration))
    if (!next) return
    setText('')
    answerStart.current = 0
    if (next.status === 'in_progress' && !next.question) finish()
    if (next.status === 'completed') finish()
  }

  if (loading) return <Spinner label="Loading your interview" />
  if (error) return <ErrorState error={error} onRetry={reload} />

  if (s.status === 'completed' || busy === 'finish' || busy === 'upload') {
    return (
      <div role="status" className="mx-auto flex max-w-lg flex-col items-center gap-3 rounded-lg border border-slate-200 bg-white p-6 text-center">
        {busy ? <Spinner label={busy === 'upload' ? 'Saving the recording' : 'Finishing'} /> : <i className="bi bi-check-circle text-4xl text-emerald-600" aria-hidden="true" />}
        <h1 className="text-xl font-semibold text-slate-900">{busy ? 'Finishing your interview…' : 'Interview complete'}</h1>
        {!busy && <p className="text-sm text-slate-600">Thank you. A recruiter will review your interview and email you the next steps.</p>}
        {message && <p className="text-sm text-amber-800">{message}</p>}
        {!busy && <Link to="/portal/interviews" className="text-sm text-indigo-700 underline">Back to my interviews</Link>}
      </div>
    )
  }
  if (!['scheduled', 'rescheduled', 'in_progress'].includes(s.status)) {
    return <ErrorState error={{ message: 'This interview is not open. Check your interviews for the current status.' }} />
  }

  const camOn = isLive(stream)
  if (s.status !== 'in_progress') {
    return (
      <div className="mx-auto flex max-w-2xl flex-col gap-4">
        <h1 className="text-xl font-semibold text-slate-900">AI interview</h1>
        <p className="text-sm text-slate-600">About {s.duration_min} minutes. The AI asks questions about the job and your CV, and may ask a follow-up. Answer out loud; you can correct the text before sending each answer.</p>
        <section className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="font-semibold text-slate-900">1. Camera and microphone</h2>
          {camOn ? <VideoPreview stream={stream} label="Your camera" className="aspect-video w-full max-w-xs" /> : <Button variant="secondary" icon="bi-camera-video" className="self-start" onClick={camera}>Turn on camera and microphone</Button>}
          {!canListen() && <p className="text-sm text-amber-800">This browser cannot turn speech into text. You can type your answers instead.</p>}
        </section>
        <section className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="font-semibold text-slate-900">2. Recording</h2>
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            I agree that this interview is recorded (video, audio and text) for the hiring team. The recording is deleted after the retention period; my scores are kept.
          </label>
          <p className="text-xs text-slate-500">If you do not agree, the interview still runs without a recording.</p>
        </section>
        {message && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{message}</p>}
        <Button className="min-h-12" icon="bi-play-fill" busy={busy === 'start'} disabled={!camOn} onClick={() => call('start', () => startAI(id, consent))}>Start interview</Button>
      </div>
    )
  }

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <header className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-3">
        <div>
          <h1 className="font-semibold text-slate-900">AI interview</h1>
          <p className="text-xs text-slate-500">{s.answered} answered · {s.total} questions{s.recording_allowed ? ' · recording' : ''}</p>
        </div>
        <Timer seconds={s.seconds_left} onExpire={finish} />
      </header>
      {!camOn && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
          Turn your camera back on to continue.
          <Button variant="secondary" icon="bi-camera-video" onClick={camera}>Turn on</Button>
        </div>
      )}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-[1fr_220px]">
        <section className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-4">
          {question ? (
            <>
              <div>
                {question.follow_up && <span className="mb-1 inline-block rounded-full bg-indigo-100 px-2 py-0.5 text-xs text-indigo-800">Follow-up</span>}
                <p className="text-lg font-medium text-slate-900">{question.text}</p>
                <button type="button" onClick={() => speak(question.text)} className="mt-1 text-sm text-indigo-700 underline"><i className="bi bi-volume-up mr-1" aria-hidden="true" />Hear again</button>
              </div>
              {answering && (
                <div aria-live="polite" className="min-h-16 rounded-md bg-slate-900 p-3 text-sm text-white">
                  {text} <span className="text-slate-400">{interim}</span>
                  {!text && !interim && <span className="text-slate-400">Listening… start speaking.</span>}
                </div>
              )}
              {!answering && (
                <TextArea label="Your answer (you can correct or type it)" rows={5} value={text} onChange={(e) => setText(e.target.value)} />
              )}
              {message && <p role="alert" className="text-sm text-red-700">{message}</p>}
              <div className="flex flex-wrap gap-2">
                {canListen() && !answering && <Button variant="secondary" icon="bi-mic" disabled={!camOn} onClick={startAnswer}>{text ? 'Answer again' : 'Start answering'}</Button>}
                {answering && <Button variant="danger" icon="bi-stop-circle" onClick={stopAnswer}>Stop</Button>}
                {!answering && <Button icon="bi-send" busy={busy === 'answer'} disabled={!text.trim() || !camOn} onClick={() => submit(text.trim())}>Send answer</Button>}
                {!answering && <Button variant="ghost" disabled={busy === 'answer' || !camOn} onClick={() => submit('')}>Skip</Button>}
              </div>
            </>
          ) : (
            <Spinner label="Preparing the next question" />
          )}
        </section>
        <aside className="flex flex-col gap-2">
          <VideoPreview stream={stream} label="You" className="aspect-video w-full" />
          <Button variant="secondary" onClick={() => setEnding(true)}>End interview</Button>
        </aside>
      </div>
      <ConfirmDialog open={ending} title="End the interview now?" confirmLabel="End interview"
        text={`You answered ${s.answered} of ${s.total} questions. Questions you did not answer score zero.`}
        onConfirm={() => { setEnding(false); finish() }} onClose={() => setEnding(false)} />
    </div>
  )
}
