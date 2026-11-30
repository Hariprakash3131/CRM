// Browser-side sensing settings for proctoring. These only decide WHEN to report something;
// the server owns strikes, points, integrity score, freeze and pass/fail (CLAUDE.md rule 6).

export const SENSING = {
  noFaceMs: 5000, // no face in view this long -> no_face
  multipleFacesMs: 2000, // more than one face this long -> multiple_faces
  lookingAwayMs: 5000, // head turned away this long -> looking_away (never a reason to reject alone)
  voiceMs: 3000, // sustained sound this long -> voice_detected
  voiceLevel: 0.12, // 0..1 RMS level counted as speech
  headTurnRatio: 0.35, // nose offset from eye centre / eye distance
  sampleEveryMs: 500, // face check interval
  cooldownMs: 15000, // the same kind is not reported again within this time
  clipMs: 10000, // evidence clip length after a violation
  minFaceConfidence: 0.6,
}

// Where MediaPipe loads from (served by us; see scripts/copy-mediapipe.mjs).
export const MEDIAPIPE = {
  wasmBase: '/mediapipe/wasm',
  faceModel: '/mediapipe/blaze_face_short_range.tflite',
  embedderModel: '/mediapipe/mobilenet_v3_small.tflite',
}

// Plain words for the candidate. Kinds match the API's ViolationKind.
export const VIOLATION_TEXT = {
  no_face: 'We could not see your face.',
  multiple_faces: 'More than one person was in the camera view.',
  looking_away: 'You looked away from the screen for a while.',
  voice_detected: 'We heard talking.',
  tab_switch: 'You left the test tab or window.',
  fullscreen_exit: 'You left full screen.',
  screen_share_stopped: 'Screen sharing stopped.',
  copy_paste: 'Copy and paste are not allowed.',
  phone_detected: 'A phone was seen.',
}
