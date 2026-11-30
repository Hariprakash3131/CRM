// Camera / microphone / screen / full screen helpers for the test pages (no React here).

export async function getCameraAndMic() {
  if (!navigator.mediaDevices?.getUserMedia) throw new Error('This browser cannot use the camera. Please use Chrome, Edge or Firefox on a computer.')
  return navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 }, audio: true })
}

// The whole screen must be shared, not a tab or a window (the API also checks the flag).
export async function getWholeScreen() {
  if (!navigator.mediaDevices?.getDisplayMedia) throw new Error('This browser cannot share the screen. Please use a computer.')
  const stream = await navigator.mediaDevices.getDisplayMedia({ video: { displaySurface: 'monitor' }, audio: false })
  const surface = stream.getVideoTracks()[0]?.getSettings?.().displaySurface
  if (surface && surface !== 'monitor') {
    stream.getTracks().forEach((t) => t.stop())
    throw new Error('Please share your entire screen, not a tab or a window.')
  }
  return stream
}

export async function enterFullscreen() {
  if (!document.fullscreenElement) await document.documentElement.requestFullscreen()
}

export const isFullscreen = () => Boolean(document.fullscreenElement)

export function stopStream(stream) {
  stream?.getTracks().forEach((t) => t.stop())
}

export const isLive = (stream) => Boolean(stream?.getTracks().some((t) => t.readyState === 'live'))

// One frame of a <video> as a JPEG blob (ID photo, screenshot evidence).
export function grabFrame(video, quality = 0.8) {
  const canvas = document.createElement('canvas')
  canvas.width = video.videoWidth || 640
  canvas.height = video.videoHeight || 480
  canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height)
  return new Promise((resolve) => canvas.toBlob((b) => resolve(b), 'image/jpeg', quality))
}

// Records `ms` of a stream as webm (evidence clip after a violation).
export function recordClip(stream, ms) {
  return new Promise((resolve, reject) => {
    if (!window.MediaRecorder || !isLive(stream)) return resolve(null)
    const type = MediaRecorder.isTypeSupported('video/webm;codecs=vp8,opus') ? 'video/webm;codecs=vp8,opus' : 'video/webm'
    const chunks = []
    let rec
    try {
      rec = new MediaRecorder(stream, { mimeType: type })
    } catch (err) {
      return reject(err)
    }
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data)
    rec.onstop = () => resolve(chunks.length ? new Blob(chunks, { type: 'video/webm' }) : null)
    rec.start()
    setTimeout(() => rec.state !== 'inactive' && rec.stop(), ms)
  })
}
