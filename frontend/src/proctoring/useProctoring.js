import { useEffect, useRef } from 'react'
import { getUploadUrl, reportViolation, uploadBlob } from '../api/aptitude.js'
import { SENSING } from '../config/proctoring.js'
import { watchFaces } from './faceWatcher.js'
import { grabFrame, recordClip } from './media.js'
import { cooldownFilter, watchPage } from './pageWatcher.js'

// While `active`, watches the page, microphone and camera; reports each event to the API and
// hands the server's answer ({ action, strikes, status }) to onResult. Evidence (screenshot +
// short camera clip) uploads in the background after the server has saved the violation.
export default function useProctoring({ active, attemptId, token, camStream, screenStream, camVideo, screenVideo, onResult, onError }) {
  const handlers = useRef({ onResult, onError })
  handlers.current = { onResult, onError }

  useEffect(() => {
    if (!active) return undefined
    const allow = cooldownFilter()
    let stopped = false

    const evidence = async (violationId) => {
      try {
        if (screenVideo.current) {
          const shot = await grabFrame(screenVideo.current)
          if (shot) await uploadBlob(await getUploadUrl(attemptId, token, 'screenshot', 'image/jpeg', violationId), shot)
        }
        const clip = await recordClip(camStream, SENSING.clipMs)
        if (clip) await uploadBlob(await getUploadUrl(attemptId, token, 'clip', 'video/webm', violationId), clip)
      } catch {
        // evidence is best effort; the violation itself is already saved on the server
      }
    }

    const onEvent = async (kind, detail = {}) => {
      if (stopped || !allow(kind)) return
      try {
        const result = await reportViolation(attemptId, token, kind, detail)
        handlers.current.onResult?.({ ...result, kind })
        evidence(result.violation)
      } catch (err) {
        handlers.current.onError?.(err)
      }
    }

    const stopPage = watchPage({ screenStream, micStream: camStream, onEvent })
    let stopFaces = () => {}
    if (camVideo.current) {
      watchFaces(camVideo.current, onEvent, () => handlers.current.onError?.({ message: 'Face checks could not start on this browser; other checks still run.' }))
        .then((stop) => {
          if (stopped) stop()
          else stopFaces = stop
        })
    }
    return () => {
      stopped = true
      stopPage()
      stopFaces()
    }
  }, [active, attemptId, token, camStream, screenStream, camVideo, screenVideo])
}
