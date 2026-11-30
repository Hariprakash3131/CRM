import { MEDIAPIPE } from '../config/proctoring.js'

// ID check in the browser: find the face in a live snapshot and the face on the ID card,
// then compare the two crops with MediaPipe's image embedder (cosine similarity, 0..1).
// This is a similarity hint, not face recognition: the server only gates on it, and the
// recruiter sees the ID photo when reviewing a flagged test.
let tools = null

async function load() {
  if (!tools) {
    tools = (async () => {
      const { FaceDetector, FilesetResolver, ImageEmbedder } = await import('@mediapipe/tasks-vision')
      const files = await FilesetResolver.forVisionTasks(MEDIAPIPE.wasmBase)
      const detector = await FaceDetector.createFromOptions(files, {
        baseOptions: { modelAssetPath: MEDIAPIPE.faceModel },
        runningMode: 'IMAGE',
        minDetectionConfidence: 0.5,
      })
      const embedder = await ImageEmbedder.createFromOptions(files, {
        baseOptions: { modelAssetPath: MEDIAPIPE.embedderModel },
        runningMode: 'IMAGE',
        l2Normalize: true,
      })
      return { detector, embedder, ImageEmbedder }
    })().catch((err) => {
      tools = null
      throw err
    })
  }
  return tools
}

export function snapshot(video) {
  const canvas = document.createElement('canvas')
  canvas.width = video.videoWidth || 640
  canvas.height = video.videoHeight || 480
  canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height)
  return canvas
}

// Largest face, padded by 20%, as its own canvas.
function cropLargestFace(detector, canvas) {
  const faces = detector.detect(canvas).detections || []
  if (!faces.length) return null
  const box = faces.map((d) => d.boundingBox).sort((a, b) => b.width * b.height - a.width * a.height)[0]
  const pad = 0.2
  const x = Math.max(0, box.originX - box.width * pad)
  const y = Math.max(0, box.originY - box.height * pad)
  const w = Math.min(canvas.width - x, box.width * (1 + 2 * pad))
  const h = Math.min(canvas.height - y, box.height * (1 + 2 * pad))
  const out = document.createElement('canvas')
  out.width = 224
  out.height = 224
  out.getContext('2d').drawImage(canvas, x, y, w, h, 0, 0, 224, 224)
  return out
}

// -> { score } in 0..1, or throws an Error with a message for the candidate.
export async function compareFaces(selfieCanvas, idCanvas) {
  const { detector, embedder, ImageEmbedder } = await load()
  const live = cropLargestFace(detector, selfieCanvas)
  if (!live) throw new Error('We could not find your face in the photo. Face the camera in good light.')
  const card = cropLargestFace(detector, idCanvas)
  if (!card) throw new Error('We could not find a face on the ID card. Hold it closer to the camera.')
  const a = embedder.embed(live).embeddings[0]
  const b = embedder.embed(card).embeddings[0]
  const cos = ImageEmbedder.cosineSimilarity(a, b)
  return { score: Math.max(0, Math.min(1, +cos.toFixed(3))) }
}

export const toJpeg = (canvas, quality = 0.85) =>
  new Promise((resolve) => canvas.toBlob((b) => resolve(b), 'image/jpeg', quality))
