import { useEffect, useState } from 'react'
import Button from '../ui/Button.jsx'
import VideoPreview from './VideoPreview.jsx'
import { enterFullscreen, getCameraAndMic, getWholeScreen, isFullscreen, isLive, stopStream } from '../../proctoring/media.js'

function Row({ ok, label, action }) {
  return (
    <li className="flex flex-col gap-2 rounded-md border border-slate-200 bg-white p-3 sm:flex-row sm:items-center sm:justify-between">
      <span className="flex items-center gap-2 text-sm">
        <i className={`bi ${ok ? 'bi-check-circle-fill text-emerald-600' : 'bi-circle text-slate-400'}`} aria-hidden="true" />
        {label}
        <span className="sr-only">{ok ? '(ready)' : '(not ready)'}</span>
      </span>
      {!ok && action}
    </li>
  )
}

// Camera + microphone, whole-screen share and full screen. The test cannot start without all
// three (the API checks the flags too). Calls onChange({ cam, screen, fullscreen }).
export default function MediaPermissionCheck({ camStream, screenStream, onStreams, onChange }) {
  const [error, setError] = useState('')
  const [full, setFull] = useState(isFullscreen())
  const camOk = isLive(camStream) && camStream.getAudioTracks().length > 0
  const screenOk = isLive(screenStream)

  useEffect(() => {
    const onFs = () => setFull(isFullscreen())
    document.addEventListener('fullscreenchange', onFs)
    return () => document.removeEventListener('fullscreenchange', onFs)
  }, [])
  useEffect(() => {
    onChange?.({ camera: camOk, microphone: camOk, screen_share: screenOk, fullscreen: full })
  }, [camOk, screenOk, full, onChange])

  const run = async (fn) => {
    setError('')
    try {
      await fn()
    } catch (err) {
      setError(err.name === 'NotAllowedError' ? 'Permission was refused. Allow it in the browser bar and try again.' : err.message)
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <ul className="flex flex-col gap-2">
        <Row ok={camOk} label="Camera and microphone"
          action={<Button variant="secondary" icon="bi-camera-video" onClick={() => run(async () => { stopStream(camStream); onStreams(await getCameraAndMic(), screenStream) })}>Turn on</Button>} />
        <Row ok={screenOk} label="Share your entire screen"
          action={<Button variant="secondary" icon="bi-display" onClick={() => run(async () => { stopStream(screenStream); onStreams(camStream, await getWholeScreen()) })}>Share screen</Button>} />
        <Row ok={full} label="Full screen"
          action={<Button variant="secondary" icon="bi-arrows-fullscreen" onClick={() => run(enterFullscreen)}>Enter full screen</Button>} />
      </ul>
      {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      {camOk && <VideoPreview stream={camStream} label="Your camera" className="aspect-video w-full max-w-xs" />}
    </div>
  )
}
