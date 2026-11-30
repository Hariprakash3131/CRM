import { useCallback, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getUploadUrl, openTest, sendConsent, sendPrecheck, startTest, uploadBlob } from '../../api/aptitude.js'
import useAsync from '../../hooks/useAsync.js'
import IdCheck from '../../components/proctoring/IdCheck.jsx'
import MediaPermissionCheck from '../../components/proctoring/MediaPermissionCheck.jsx'
import Button from '../../components/ui/Button.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import useTestSession from '../../proctoring/useTestSession.js'

const FINISHED = ['submitted', 'expired', 'frozen', 'terminated']
const FINISHED_TEXT = {
  submitted: 'You have already submitted this test. Results come by email.',
  expired: 'The time for this test is over.',
  frozen: 'This test was stopped after 3 violations. A recruiter will review it and contact you.',
  terminated: 'This test was ended after 3 violations.',
}

function Step({ n, title, done, children }) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-3 flex items-center gap-2 font-semibold text-slate-900">
        <span className={`flex h-6 w-6 items-center justify-center rounded-full text-xs ${done ? 'bg-emerald-600 text-white' : 'bg-slate-200 text-slate-700'}`}>
          {done ? <i className="bi bi-check" aria-hidden="true" /> : n}
        </span>
        {title}
      </h2>
      {children}
    </section>
  )
}

// /portal/tests/:token — devices, ID photo, rules + consent, then start.
export default function TestPrecheckPage() {
  const navigate = useNavigate()
  const { token, camStream, screenStream, setStreams } = useTestSession()
  const { data, loading, error, reload } = useAsync(() => openTest(token), [token])
  const [state, setState] = useState(null)
  const [flags, setFlags] = useState({})
  const [idPhoto, setIdPhoto] = useState(null) // { path, score }
  const [rules, setRules] = useState(false)
  const [recording, setRecording] = useState(false)
  const [busy, setBusy] = useState('')
  const [message, setMessage] = useState('')
  const test = state || data
  const onFlags = useCallback((f) => setFlags(f), [])

  const call = async (name, fn) => {
    setBusy(name)
    setMessage('')
    try {
      const next = await fn()
      if (next) setState(next)
      return next
    } catch (err) {
      setMessage(err.message)
      return null
    } finally {
      setBusy('')
    }
  }

  if (loading) return <Spinner label="Opening your test" />
  if (error) {
    return (
      <div className="w-full max-w-lg">
        <ErrorState error={error.status === 404 || error.status === 410 ? { message: error.message || 'This test link is not valid or has expired.' } : error} onRetry={error.status >= 500 || !error.status ? reload : undefined} />
      </div>
    )
  }
  if (FINISHED.includes(test.status)) {
    return <p role="status" className="w-full max-w-lg rounded-lg border border-slate-200 bg-white p-6 text-center text-slate-700">{FINISHED_TEXT[test.status]}</p>
  }

  const devicesOk = flags.camera && flags.microphone && flags.screen_share && flags.fullscreen
  const saveChecks = () =>
    call('precheck', () => sendPrecheck(token, { ...flags, id_photo_path: idPhoto?.path || '', id_match_score: idPhoto?.score ?? null }))
  const uploadId = async ({ blob, score }) => {
    const target = await getUploadUrl(test.attempt_id, token, 'id_photo', 'image/jpeg')
    const path = await uploadBlob(target, blob)
    setIdPhoto({ path, score })
  }

  return (
    <div className="flex w-full max-w-2xl flex-col gap-4">
      <header>
        <h1 className="text-xl font-semibold text-slate-900">{test.test}</h1>
        <p className="mt-1 text-sm text-slate-600">
          {test.question_count} questions · {test.duration_min} minutes · link valid until {new Date(test.expires_at).toLocaleString('en-IN')}
        </p>
        <p className="mt-2 rounded-md bg-amber-50 p-3 text-sm text-amber-900">Use a laptop or desktop computer with a camera. The test cannot be taken on a phone.</p>
      </header>

      {test.status === 'in_progress' ? (
        <section className="rounded-lg border border-slate-200 bg-white p-4">
          <p className="mb-3 text-sm text-slate-700">Your test is in progress. The timer is still running.</p>
          <Button icon="bi-play-fill" onClick={() => navigate('run')}>Continue the test</Button>
        </section>
      ) : (
        <>
          <Step n={1} title="Camera, microphone and screen" done={devicesOk}>
            <MediaPermissionCheck camStream={camStream} screenStream={screenStream} onStreams={setStreams} onChange={onFlags} />
          </Step>
          <Step n={2} title="Photo ID" done={Boolean(idPhoto)}>
            {flags.camera ? <IdCheck camStream={camStream} onDone={uploadId} /> : <p className="text-sm text-slate-500">Turn on the camera first.</p>}
          </Step>
          <Step n={3} title="Save checks" done={test.precheck_passed}>
            <Button busy={busy === 'precheck'} disabled={!devicesOk || !idPhoto} onClick={saveChecks}>Save checks</Button>
            {test.precheck_problems?.length > 0 && state && (
              <ul className="mt-3 list-disc pl-5 text-sm text-red-700">{test.precheck_problems.map((p) => <li key={p}>{p}</li>)}</ul>
            )}
          </Step>
          <Step n={4} title="Rules and consent" done={test.consent_given}>
            <ul className="mb-3 list-disc pl-5 text-sm text-slate-700">{test.rules.map((r) => <li key={r}>{r}</li>)}</ul>
            {!test.consent_given && (
              <div className="flex flex-col gap-2">
                <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={rules} onChange={(e) => setRules(e.target.checked)} />I have read and accept the test rules.</label>
                <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={recording} onChange={(e) => setRecording(e.target.checked)} />I agree that my camera, microphone and screen are monitored, and that short clips are saved when a rule is broken. Clips are deleted after the retention period.</label>
                <Button className="self-start" busy={busy === 'consent'} disabled={!rules || !recording} onClick={() => call('consent', () => sendConsent(token, true, true))}>I agree</Button>
              </div>
            )}
          </Step>
          {message && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{message}</p>}
          <Button icon="bi-play-fill" className="min-h-12 text-base" busy={busy === 'start'}
            disabled={!test.precheck_passed || !test.consent_given || !devicesOk}
            onClick={async () => { if (await call('start', () => startTest(token))) navigate('run') }}>
            Start the test
          </Button>
        </>
      )}
    </div>
  )
}
