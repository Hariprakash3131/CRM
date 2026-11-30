import { SENSING } from '../config/proctoring.js'

// Page-level events: tab switch, leaving full screen, copy/paste, screen share stopped and
// sustained sound on the microphone. Returns a stop function.
export function watchPage({ screenStream, micStream, onEvent }) {
  const offs = []
  const on = (target, name, fn, opts) => {
    target.addEventListener(name, fn, opts)
    offs.push(() => target.removeEventListener(name, fn, opts))
  }

  on(document, 'visibilitychange', () => document.hidden && onEvent('tab_switch', { via: 'hidden' }))
  on(window, 'blur', () => !document.hidden && onEvent('tab_switch', { via: 'blur' }))
  on(document, 'fullscreenchange', () => !document.fullscreenElement && onEvent('fullscreen_exit'))
  const block = (e) => {
    e.preventDefault()
    onEvent('copy_paste', { action: e.type })
  }
  ;['copy', 'cut', 'paste'].forEach((n) => on(document, n, block))
  on(document, 'contextmenu', (e) => e.preventDefault())

  const screenTrack = screenStream?.getVideoTracks()[0]
  if (screenTrack) on(screenTrack, 'ended', () => onEvent('screen_share_stopped'))

  // microphone level
  let audioCtx = null
  let timer = null
  if (micStream?.getAudioTracks().length && (window.AudioContext || window.webkitAudioContext)) {
    audioCtx = new (window.AudioContext || window.webkitAudioContext)()
    const analyser = audioCtx.createAnalyser()
    analyser.fftSize = 1024
    audioCtx.createMediaStreamSource(micStream).connect(analyser)
    const buf = new Float32Array(analyser.fftSize)
    let loudSince = null
    const tick = () => {
      analyser.getFloatTimeDomainData(buf)
      const rms = Math.sqrt(buf.reduce((s, v) => s + v * v, 0) / buf.length)
      const now = performance.now()
      if (rms >= SENSING.voiceLevel) {
        loudSince ??= now
        if (now - loudSince >= SENSING.voiceMs) {
          onEvent('voice_detected', { level: +rms.toFixed(3) })
          loudSince = now
        }
      } else {
        loudSince = null
      }
      timer = setTimeout(tick, 250)
    }
    tick()
  }

  return () => {
    offs.forEach((off) => off())
    clearTimeout(timer)
    audioCtx?.close()
  }
}

// Drops repeats of the same kind inside the cooldown, so one long event is one report.
export function cooldownFilter(ms = SENSING.cooldownMs, now = () => Date.now()) {
  const last = {}
  return (kind) => {
    const t = now()
    if (last[kind] != null && t - last[kind] < ms) return false
    last[kind] = t
    return true
  }
}
