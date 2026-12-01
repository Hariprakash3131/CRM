import { useEffect, useRef } from 'react'

// The conversation: "in" messages on the right (mine), the others on the left.
export default function ChatThread({ messages, typing, mineLabel = 'You', otherLabel = 'Assistant' }) {
  const end = useRef(null)
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: 'end' })
  }, [messages.length, typing])
  return (
    <ol className="flex flex-1 flex-col gap-2 overflow-y-auto p-3" aria-live="polite" aria-label="Chat messages">
      {messages.map((m) => (
        <li key={m.id} className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm whitespace-pre-line ${m.direction === 'in'
          ? 'self-end rounded-br-sm bg-indigo-600 text-white'
          : 'self-start rounded-bl-sm bg-slate-100 text-slate-800'} ${m.pending ? 'opacity-60' : ''}`}>
          <span className="sr-only">{m.direction === 'in' ? mineLabel : otherLabel}: </span>
          {m.text}
        </li>
      ))}
      {typing && <li className="self-start rounded-2xl bg-slate-100 px-3 py-2 text-sm text-slate-500">Typing…</li>}
      <li ref={end} aria-hidden="true" />
    </ol>
  )
}
