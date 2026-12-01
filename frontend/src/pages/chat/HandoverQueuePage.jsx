import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { getHandover, listHandovers, releaseHandover, replyHandover, takeHandover } from '../../api/chat.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import ChatThread from '../../components/chat/ChatThread.jsx'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { CHAT_STATES, POLL_MS } from '../../config/chat.js'

const when = (v) => (v ? new Date(v).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '–')
const SLOT_LABEL = {
  education: 'Education', experience: 'Experience', role: 'Role wanted', skills: 'Skills', projects: 'Projects',
  expected_ctc: 'Expected CTC', notice_period: 'Notice period', availability: 'Availability',
}

// /app/chat/handovers — chats the bot handed to a person (low confidence or asked for a human).
export default function HandoverQueuePage() {
  const { user } = useAuth()
  const { notify } = useToast()
  const [params, setParams] = useSearchParams()
  const state = params.get('state') || 'handed_over' // in the address, so the filter survives a reload
  const setState = (v) => setParams(v === 'handed_over' ? {} : { state: v }, { replace: true })
  const list = useAsync(() => listHandovers({ state, page_size: 50 }), [state])
  const [openId, setOpenId] = useState(null)
  const detail = useAsync(() => (openId ? getHandover(openId) : Promise.resolve(null)), [openId])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState('')

  // new candidate messages arrive while the chat is open
  useEffect(() => {
    if (!openId) return undefined
    const t = setInterval(() => detail.reload(), POLL_MS)
    return () => clearInterval(t)
  }, [openId, detail])

  const act = async (name, fn, ok) => {
    setBusy(name)
    try {
      await fn()
      if (ok) notify(ok)
      detail.reload()
      list.reload()
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy('')
    }
  }
  const s = detail.data
  const mine = s?.handed_over_to === user?.id

  return (
    <>
      <PageHeader title="Chat handovers" subtitle="Chats the assistant passed to a person. Take one, reply, then give it back to the bot." />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <section className={`flex flex-col gap-3 ${openId ? 'max-lg:hidden' : ''}`}>
          <Select aria-label="Chat state" options={CHAT_STATES} value={state} onChange={(e) => { setState(e.target.value); setOpenId(null) }} />
          {list.loading && <Spinner label="Loading chats" />}
          {list.error && <ErrorState error={list.error} onRetry={list.reload} />}
          {list.data && list.data.results.length === 0 && <EmptyState icon="bi-chat-square-text" title="No chats here" text={state === 'handed_over' ? 'Nobody is waiting for a recruiter.' : undefined} />}
          <ul className="flex flex-col gap-2">
            {list.data?.results.map((h) => (
              <li key={h.id}>
                <button type="button" onClick={() => setOpenId(h.id)} aria-current={openId === h.id}
                  className={`flex w-full flex-col gap-1 rounded-lg border bg-white p-3 text-left text-sm ${openId === h.id ? 'border-indigo-400' : 'border-slate-200 hover:border-indigo-300'}`}>
                  <span className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium text-slate-900">{h.name || `Chat #${h.id}`}</span>
                    <Badge tone={h.channel === 'whatsapp' ? 'green' : 'blue'}>{h.channel === 'whatsapp' ? 'WhatsApp' : 'Website'}</Badge>
                  </span>
                  <span className="truncate text-slate-600">{h.last_message || '–'}</span>
                  <span className="text-xs text-slate-500">{h.job_title ? `${h.job_title} · ` : ''}{when(h.last_message_at)}{h.handed_over_to_name ? ` · with ${h.handed_over_to_name}` : ''}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>

        <section className={`flex min-h-[28rem] flex-col rounded-lg border border-slate-200 bg-white ${openId ? '' : 'max-lg:hidden'}`}>
          {!openId && <p className="m-auto p-6 text-sm text-slate-500">Choose a chat to read it.</p>}
          {openId && detail.loading && !s && <Spinner label="Loading chat" />}
          {openId && detail.error && <ErrorState error={detail.error} onRetry={detail.reload} />}
          {s && (
            <>
              <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 p-3">
                <div className="min-w-0">
                  <button type="button" onClick={() => setOpenId(null)} className="mb-1 text-sm text-indigo-700 lg:hidden"><i className="bi bi-arrow-left mr-1" aria-hidden="true" />All chats</button>
                  <p className="font-semibold text-slate-900">{s.name || `Chat #${s.id}`}</p>
                  <p className="text-xs text-slate-500">{s.language.toUpperCase()} · {s.channel === 'whatsapp' ? 'WhatsApp' : 'Website'}{s.handed_over_to_name ? ` · with ${s.handed_over_to_name}` : ''}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {s.candidate && <Link to={`/app/candidates/${s.candidate}`} className="inline-flex min-h-10 items-center rounded-md border border-slate-300 px-3 text-sm">Candidate</Link>}
                  {!mine && <Button variant="secondary" busy={busy === 'take'} onClick={() => act('take', () => takeHandover(s.id), 'You took this chat')}>Take chat</Button>}
                  {s.state === 'handed_over' && <Button variant="secondary" busy={busy === 'release'} onClick={() => act('release', () => releaseHandover(s.id), 'Given back to the assistant')}>Give back to bot</Button>}
                </div>
              </header>
              {Object.keys(s.answers || {}).length > 0 && (
                <dl className="grid grid-cols-2 gap-2 border-b border-slate-100 p-3 text-xs sm:grid-cols-3">
                  {Object.entries(s.answers).map(([k, v]) => (
                    <div key={k} className="min-w-0"><dt className="text-slate-500">{SLOT_LABEL[k] || k}</dt><dd className="break-words text-slate-800">{String(v)}</dd></div>
                  ))}
                </dl>
              )}
              <ChatThread mineLabel="Assistant or recruiter" otherLabel="Candidate" messages={s.messages.map((m) => ({ ...m, direction: m.direction === 'in' ? 'out' : 'in' }))} />
              {s.state === 'handed_over' ? (
                <form className="flex items-end gap-2 border-t border-slate-200 p-2"
                  onSubmit={(e) => { e.preventDefault(); if (text.trim()) act('reply', () => replyHandover(s.id, text.trim())).then(() => setText('')) }}>
                  <label htmlFor="reply-box" className="sr-only">Reply</label>
                  <textarea id="reply-box" rows={2} value={text} onChange={(e) => setText(e.target.value)} placeholder="Reply to the candidate"
                    className="min-h-10 min-w-0 flex-1 resize-none rounded-md border border-slate-300 px-3 py-2 text-sm" />
                  <Button type="submit" icon="bi-send" busy={busy === 'reply'} disabled={!text.trim()}>Send</Button>
                </form>
              ) : (
                <p className="border-t border-slate-200 p-3 text-xs text-slate-500">The assistant is handling this chat. Take it to reply.</p>
              )}
            </>
          )}
        </section>
      </div>
    </>
  )
}
