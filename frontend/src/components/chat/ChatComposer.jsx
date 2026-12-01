import { useRef, useState } from 'react'
import { CV_MAX } from '../../config/chat.js'

// Message box with a CV button (PDF / Word). When the bot asks for the CV, the button says so.
export default function ChatComposer({ disabled, askingCv, onSend, onCv, onError }) {
  const [text, setText] = useState('')
  const file = useRef(null)
  const submit = (e) => {
    e.preventDefault()
    if (!text.trim()) return
    onSend(text.trim())
    setText('')
  }
  const pick = (f) => {
    if (!f) return
    const ok = /\.(pdf|docx?)$/i.test(f.name)
    if (!ok) return onError('Send your CV as a PDF or Word file.')
    if (f.size > CV_MAX) return onError('The CV must be 5 MB or smaller.')
    return onCv(f)
  }
  return (
    <form onSubmit={submit} className="flex items-end gap-2 border-t border-slate-200 p-2">
      <button type="button" onClick={() => file.current?.click()} disabled={disabled} aria-label="Send your CV"
        className={`flex min-h-10 shrink-0 items-center gap-1 rounded-full px-3 text-sm ${askingCv ? 'bg-indigo-100 font-medium text-indigo-800' : 'text-slate-600 hover:bg-slate-100'}`}>
        <i className="bi bi-paperclip" aria-hidden="true" />{askingCv && 'CV'}
      </button>
      <input ref={file} type="file" accept=".pdf,.doc,.docx" className="sr-only" tabIndex={-1} aria-hidden="true"
        onChange={(e) => { pick(e.target.files[0]); e.target.value = '' }} />
      <label htmlFor="chat-input" className="sr-only">Message</label>
      <textarea id="chat-input" rows={1} value={text} disabled={disabled} placeholder="Type a message"
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) submit(e) }}
        className="max-h-28 min-h-10 min-w-0 flex-1 resize-none rounded-2xl border border-slate-300 px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-indigo-500" />
      <button type="submit" disabled={disabled || !text.trim()} aria-label="Send"
        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-white disabled:bg-indigo-300">
        <i className="bi bi-send" aria-hidden="true" />
      </button>
    </form>
  )
}
