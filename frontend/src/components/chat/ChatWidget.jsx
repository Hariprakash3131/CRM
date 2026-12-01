import { useState } from 'react'
import useChat from '../../chat/useChat.js'
import { LANGUAGES } from '../../config/chat.js'
import ChatComposer from './ChatComposer.jsx'
import ChatStart from './ChatStart.jsx'
import ChatThread from './ChatThread.jsx'

// Floating chat on the career pages and in the candidate portal. Full screen on phones,
// a panel in the corner on larger screens.
export default function ChatWidget({ company, job }) {
  const [open, setOpen] = useState(false)
  const [localError, setLocalError] = useState('')
  const c = useChat(company, job)
  if (!company) return null
  const handedOver = c.chat?.state === 'handed_over'
  const error = localError || c.error

  return (
    <>
      {!open && (
        <button type="button" onClick={() => setOpen(true)} aria-label="Open chat"
          className="fixed right-4 bottom-4 z-40 flex h-14 items-center gap-2 rounded-full bg-indigo-600 px-5 font-medium text-white shadow-lg hover:bg-indigo-700">
          <i className="bi bi-chat-dots text-xl" aria-hidden="true" /> <span className="hidden sm:inline">Chat with us</span>
        </button>
      )}
      {open && (
        <section role="dialog" aria-label="Hiring assistant chat"
          className="fixed inset-0 z-50 flex flex-col bg-white shadow-2xl sm:inset-auto sm:right-4 sm:bottom-4 sm:h-[560px] sm:w-96 sm:rounded-xl sm:border sm:border-slate-200">
          <header className="flex items-center gap-2 border-b border-slate-200 px-3 py-2">
            <i className="bi bi-robot text-lg text-indigo-600" aria-hidden="true" />
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold text-slate-900">Hiring assistant</p>
              <p className="text-xs text-slate-500">{handedOver ? 'A recruiter is answering' : 'AI assistant · a person decides on hiring'}</p>
            </div>
            {c.chat && (
              <select aria-label="Chat language" value={c.chat.language} onChange={(e) => c.language(e.target.value)} disabled={c.busy}
                className="h-9 rounded-md border border-slate-300 px-1 text-xs">
                {LANGUAGES.map((l) => <option key={l.value} value={l.value}>{l.label.split(' ')[0]}</option>)}
              </select>
            )}
            <button type="button" onClick={() => setOpen(false)} aria-label="Close chat" className="rounded p-2 text-slate-500 hover:bg-slate-100">
              <i className="bi bi-x-lg" aria-hidden="true" />
            </button>
          </header>
          {!c.chat ? (
            <ChatStart busy={c.busy} error={error} onStart={c.start} />
          ) : (
            <>
              {handedOver && <p className="bg-amber-50 px-3 py-2 text-xs text-amber-900"><i className="bi bi-person-headset mr-1" aria-hidden="true" />A recruiter has joined this chat and will reply here.</p>}
              <ChatThread messages={c.messages} typing={c.busy} />
              {error && <p role="alert" className="px-3 pb-1 text-xs text-red-700">{error}</p>}
              <ChatComposer disabled={c.busy || c.chat.state === 'closed'} askingCv={c.chat.current_slot === 'cv'}
                onSend={(t) => { setLocalError(''); c.send(t) }} onCv={(f) => { setLocalError(''); c.sendCv(f) }} onError={setLocalError} />
              <button type="button" onClick={c.restart} className="pb-2 text-xs text-slate-500 underline">Start a new chat</button>
            </>
          )}
        </section>
      )}
    </>
  )
}
