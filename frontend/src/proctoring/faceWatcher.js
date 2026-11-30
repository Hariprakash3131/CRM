import { MEDIAPIPE, SENSING } from '../config/proctoring.js'

// Face checks with MediaPipe in the browser. Video never leaves the device for this; only a
// short clip is uploaded when a violation is reported. Calls onEvent(kind) when a condition
// lasts long enough: no_face, multiple_faces, looking_away.
let detectorPromise = null

async function loadDetector() {
  if (!detectorPromise) {
    detectorPromise = (async () => {
      const { FaceDetector, FilesetResolver } = await import('@mediapipe/tasks-vision')
      const files = await FilesetResolver.forVisionTasks(MEDIAPIPE.wasmBase)
      return FaceDetector.createFromOptions(files, {
        baseOptions: { modelAssetPath: MEDIAPIPE.faceModel },
        runningMode: 'VIDEO',
        minDetectionConfidence: SENSING.minFaceConfidence,
      })
    })().catch((err) => {
      detectorPromise = null
      throw err
    })
  }
  return detectorPromise
}

// BlazeFace keypoints: 0 right eye, 1 left eye, 2 nose tip. Large sideways nose offset = head turned.
export function headTurned(detection) {
  const kp = detection?.keypoints
  if (!kp || kp.length < 3) return false
  const eyeMid = (kp[0].x + kp[1].x) / 2
  const eyeDist = Math.abs(kp[0].x - kp[1].x) || 1e-6
  return Math.abs(kp[2].x - eyeMid) / eyeDist > SENSING.headTurnRatio
}

// Pure state step, so the timing rules can be tested without a camera.
// state: { since: { kind: ms }, now }, faces: detections -> kinds that crossed their threshold
export function faceStep(state, faces, now) {
  const active = {
    no_face: faces.length === 0,
    multiple_faces: faces.length > 1,
    looking_away: faces.length === 1 && headTurned(faces[0]),
  }
  const limits = { no_face: SENSING.noFaceMs, multiple_faces: SENSING.multipleFacesMs, looking_away: SENSING.lookingAwayMs }
  const fired = []
  for (const kind of Object.keys(active)) {
    if (!active[kind]) {
      delete state.since[kind]
    } else if (state.since[kind] == null) {
      state.since[kind] = now
    } else if (now - state.since[kind] >= limits[kind]) {
      fired.push(kind)
      state.since[kind] = now // keep counting from here; the cooldown stops repeats
    }
  }
  return fired
}

export async function watchFaces(video, onEvent, onError) {
  let stopped = false
  let timer = null
  const state = { since: {} }
  try {
    const detector = await loadDetector()
    const tick = () => {
      if (stopped) return
      if (video.readyState >= 2) {
        const now = performance.now()
        const faces = detector.detectForVideo(video, now).detections || []
        faceStep(state, faces, now).forEach((kind) => onEvent(kind, { faces: faces.length }))
      }
      timer = setTimeout(tick, SENSING.sampleEveryMs)
    }
    tick()
  } catch (err) {
    onError?.(err)
  }
  return () => {
    stopped = true
    clearTimeout(timer)
  }
}
