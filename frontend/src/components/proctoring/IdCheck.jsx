import { useRef, useState } from 'react'
import Button from '../ui/Button.jsx'
import VideoPreview from './VideoPreview.jsx'
import { compareFaces, snapshot, toJpeg } from '../../proctoring/faceMatch.js'

// Two snapshots: your face, then your photo ID held close to the camera. The ID photo is
// uploaded for the recruiter; the browser sends a similarity score the API checks.
// onDone({ blob, score })
export default function IdCheck({ camStream, onDone }) {
  const video = useRef(null)
  const [selfie, setSelfie] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [done, setDone] = useState(false)

  const takeId = async () => {
    setBusy(true)
    setError('')
    try {
      const card = snapshot(video.current)
      const { score } = await compareFaces(selfie, card)
      await onDone({ blob: await toJpeg(card), score })
      setDone(true)
    } catch (err) {
      setError(err.message || 'The ID check failed. Try again.')
    } finally {
      setBusy(false)
    }
  }

  if (done) return <p className="text-sm text-emerald-700"><i className="bi bi-check-circle-fill mr-1" aria-hidden="true" />ID photo saved.</p>
  return (
    <div className="flex flex-col gap-3">
      <VideoPreview ref={video} stream={camStream} label="Camera for ID check" className="aspect-video w-full max-w-xs" />
      <ol className="list-decimal pl-5 text-sm text-slate-600">
        <li>Look at the camera and take a photo of your face.</li>
        <li>Hold your photo ID close to the camera and take a second photo.</li>
      </ol>
      <div className="flex flex-wrap gap-2">
        <Button variant={selfie ? 'secondary' : 'primary'} icon="bi-person-bounding-box" onClick={() => { setError(''); setSelfie(snapshot(video.current)) }}>
          {selfie ? 'Retake face photo' : '1. Take face photo'}
        </Button>
        <Button icon="bi-person-vcard" busy={busy} disabled={!selfie} onClick={takeId}>2. Take ID photo</Button>
      </div>
      {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{error}</p>}
    </div>
  )
}
