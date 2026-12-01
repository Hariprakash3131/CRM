import { useState } from 'react'
import Button from '../ui/Button.jsx'
import Select from '../ui/Select.jsx'
import { LANGUAGES } from '../../config/chat.js'

// First screen: language and the data-use consent (the bot asks for YES if not ticked).
export default function ChatStart({ busy, error, onStart }) {
  const [language, setLanguage] = useState('en')
  const [consent, setConsent] = useState(false)
  return (
    <div className="flex flex-col gap-3 p-4">
      <p className="text-sm text-slate-700">Ask about our jobs, apply by chat, or check where your application stands. You can also send your CV here.</p>
      <Select label="Language" options={LANGUAGES} value={language} onChange={(e) => setLanguage(e.target.value)} />
      <label className="flex items-start gap-2 text-sm text-slate-700">
        <input type="checkbox" className="mt-1" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        I agree that the details I share here are used for hiring. I can ask for them to be deleted at any time.
      </label>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      <Button busy={busy} onClick={() => onStart(language, consent)} icon="bi-chat-dots">Start chat</Button>
      <p className="text-xs text-slate-500">You are chatting with an AI assistant. A recruiter can take over at any time.</p>
    </div>
  )
}
