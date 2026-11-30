import { getSpeechToken } from '../api/interviews.js'
import { SPEECH } from '../config/interviews.js'

// Speech for the AI interview room, without extra libraries:
// - speaking: Azure text-to-speech over REST with the server's 10-minute token; the browser's
//   own voice when Azure is not configured (the API answers 503 speech_unavailable)
// - listening: the browser's speech recognition for live captions; the candidate can always
//   correct or type the answer, and the text is what the API scores.

let tokenCache = null

async function azureToken() {
  if (tokenCache && tokenCache.until > Date.now()) return tokenCache
  try {
    const t = await getSpeechToken()
    tokenCache = { ...t, until: Date.now() + (t.expires_in - 30) * 1000 }
    return tokenCache
  } catch {
    tokenCache = { token: null, until: Date.now() + 5 * 60 * 1000 } // do not ask again for 5 min
    return tokenCache
  }
}

const escapeXml = (s) => s.replace(/[<>&'"]/g, (c) => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', "'": '&apos;', '"': '&quot;' })[c])

let currentAudio = null

export function stopSpeaking() {
  currentAudio?.pause()
  currentAudio = null
  window.speechSynthesis?.cancel()
}

export async function speak(text) {
  stopSpeaking()
  const t = await azureToken()
  if (t.token) {
    try {
      const res = await fetch(`https://${t.region}.tts.speech.microsoft.com/cognitiveservices/v1`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${t.token}`,
          'Content-Type': 'application/ssml+xml',
          'X-Microsoft-OutputFormat': 'audio-24khz-48kbitrate-mono-mp3',
        },
        body: `<speak version="1.0" xml:lang="${SPEECH.language}"><voice name="${SPEECH.azureVoice}">${escapeXml(text)}</voice></speak>`,
      })
      if (res.ok) {
        currentAudio = new Audio(URL.createObjectURL(await res.blob()))
        await currentAudio.play()
        return 'azure'
      }
    } catch {
      // fall through to the browser voice
    }
  }
  if (window.speechSynthesis) {
    const u = new SpeechSynthesisUtterance(text)
    u.lang = SPEECH.language
    window.speechSynthesis.speak(u)
    return 'browser'
  }
  return 'none'
}

export const canListen = () => Boolean(window.SpeechRecognition || window.webkitSpeechRecognition)

// Live captions. onText(finalText, interimText). Returns stop().
export function listen(onText, onError) {
  const Rec = window.SpeechRecognition || window.webkitSpeechRecognition
  if (!Rec) return () => {}
  const rec = new Rec()
  rec.lang = SPEECH.language
  rec.continuous = true
  rec.interimResults = true
  let finalText = ''
  let stopped = false
  rec.onresult = (e) => {
    let interim = ''
    for (let i = e.resultIndex; i < e.results.length; i += 1) {
      const r = e.results[i]
      if (r.isFinal) finalText += `${r[0].transcript.trim()} `
      else interim += r[0].transcript
    }
    onText(finalText.trim(), interim)
  }
  rec.onerror = (e) => e.error !== 'no-speech' && onError?.(e.error)
  rec.onend = () => {
    if (!stopped) rec.start() // browsers stop after silence; keep listening until told to stop
  }
  rec.start()
  return () => {
    stopped = true
    rec.stop()
  }
}
