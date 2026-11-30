// Prepares the MediaPipe files the proctoring pages load from our own server (no CDN during a
// test): copies the WASM runtime from node_modules and downloads the two models once.
// Runs before `dev` and `build`; everything lands in public/mediapipe (gitignored).
import { copyFileSync, existsSync, mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const out = join(root, 'public', 'mediapipe')
const wasmOut = join(out, 'wasm')
mkdirSync(wasmOut, { recursive: true })

const src = join(root, 'node_modules', '@mediapipe', 'tasks-vision', 'wasm')
for (const f of ['vision_wasm_internal.js', 'vision_wasm_internal.wasm']) {
  if (!existsSync(join(wasmOut, f))) copyFileSync(join(src, f), join(wasmOut, f))
}

const MODELS = {
  'blaze_face_short_range.tflite':
    'https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite',
  'mobilenet_v3_small.tflite':
    'https://storage.googleapis.com/mediapipe-models/image_embedder/mobilenet_v3_small/float32/1/mobilenet_v3_small.tflite',
}
for (const [name, url] of Object.entries(MODELS)) {
  const file = join(out, name)
  if (existsSync(file)) continue
  const res = await fetch(url)
  if (!res.ok) throw new Error(`Could not download ${name}: HTTP ${res.status}`)
  writeFileSync(file, Buffer.from(await res.arrayBuffer()))
}
console.log('mediapipe files ready in public/mediapipe')
