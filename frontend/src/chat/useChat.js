import { useCallback, useEffect, useRef, useState } from 'react'
import { chatMessages, sendChat, sendChatCv, setChatLanguage, startChat } from '../api/chat.js'
import { POLL_MS, loadChat, saveChat } from '../config/chat.js'

// Chat state for one company's widget. The server keeps the conversation; this hook keeps
// { id, token, language, state, current_slot } and the message list in step with it.
export default function useChat(company, job) {
  const [chat, setChat] = useState(() => (company ? loadChat(company) : null))
  const [messages, setMessages] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const chatRef = useRef(chat)
  chatRef.current = chat

  const remember = useCallback((next) => {
    setChat(next)
    saveChat(company, next)
  }, [company])

  const sync = useCallback(async (c = chatRef.current) => {
    if (!c) return
    try {
      setMessages(await chatMessages(c.id, c.token))
    } catch (err) {
      if (err.status === 404) remember(null) // token no longer valid: start fresh
    }
  }, [remember])

  // resume a saved chat
  useEffect(() => {
    if (chat) sync(chat)
    // only when the company changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [company])

  // a recruiter answers through the handover queue: poll while handed over
  useEffect(() => {
    if (chat?.state !== 'handed_over') return undefined
    const t = setInterval(() => sync(), POLL_MS)
    return () => clearInterval(t)
  }, [chat?.state, sync])

  const run = async (fn) => {
    setBusy(true)
    setError('')
    try {
      return await fn()
    } catch (err) {
      setError(err.fields?.cv?.[0] || err.message || 'Something went wrong. Please try again.')
      return null
    } finally {
      setBusy(false)
    }
  }
  const apply = (c, res) => {
    const next = { ...c, language: res.language, state: res.state, current_slot: res.current_slot }
    remember(next)
    return next
  }

  const start = (language, consent) =>
    run(async () => {
      const res = await startChat({ company, job, language, consent })
      const c = apply({ id: res.id, token: res.token }, res)
      await sync(c)
    })
  const send = (text) =>
    run(async () => {
      const c = chatRef.current
      setMessages((m) => [...m, { id: `local-${Date.now()}`, direction: 'in', text, pending: true }])
      await sync(apply(c, await sendChat(c.id, c.token, text)))
    })
  const sendCv = (file) =>
    run(async () => {
      const c = chatRef.current
      setMessages((m) => [...m, { id: `local-${Date.now()}`, direction: 'in', text: `[CV: ${file.name}]`, pending: true }])
      await sync(apply(c, await sendChatCv(c.id, c.token, file)))
    })
  const language = (lang) =>
    run(async () => {
      const c = chatRef.current
      await sync(apply(c, await setChatLanguage(c.id, c.token, lang)))
    })
  const restart = () => {
    remember(null)
    setMessages([])
  }

  return { chat, messages, busy, error, start, send, sendCv, language, restart }
}
