import { getRecordingUploadUrl, saveRecording } from '../api/interviews.js'
import { uploadBlob } from '../api/aptitude.js'

// Records the whole AI interview (camera + mic) when the candidate agreed, and uploads it at
// the end through the short-lived upload URL. The API refuses both calls without consent.
export function startSessionRecording(stream) {
  if (!window.MediaRecorder || !stream) return null
  const type = ['video/webm;codecs=vp8,opus', 'video/webm'].find((t) => MediaRecorder.isTypeSupported(t))
  if (!type) return null
  const chunks = []
  const rec = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: 500_000 })
  rec.ondataavailable = (e) => e.data.size && chunks.push(e.data)
  const startedAt = Date.now()
  rec.start(5000)
  return {
    async stopAndUpload(interviewId) {
      if (rec.state !== 'inactive') {
        await new Promise((resolve) => {
          rec.onstop = resolve
          rec.stop()
        })
      }
      if (!chunks.length) return null
      const blob = new Blob(chunks, { type: 'video/webm' })
      const target = await getRecordingUploadUrl(interviewId, 'video/webm')
      const path = await uploadBlob(target, blob)
      return saveRecording(interviewId, path, Math.round((Date.now() - startedAt) / 1000), blob.size)
    },
    cancel() {
      if (rec.state !== 'inactive') rec.stop()
    },
  }
}
