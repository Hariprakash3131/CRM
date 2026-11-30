import { useEffect, useRef, useState } from 'react'

// Countdown from the server's seconds_left. The server's deadline is the real one; this
// only shows it and calls onExpire once at zero.
export default function Timer({ seconds, onExpire }) {
  const [left, setLeft] = useState(seconds)
  const end = useRef(Date.now() + seconds * 1000)
  const fired = useRef(false)
  useEffect(() => {
    end.current = Date.now() + seconds * 1000
    fired.current = false
    setLeft(seconds)
  }, [seconds])
  useEffect(() => {
    const t = setInterval(() => {
      const s = Math.max(0, Math.round((end.current - Date.now()) / 1000))
      setLeft(s)
      if (s === 0 && !fired.current) {
        fired.current = true
        onExpire?.()
      }
    }, 1000)
    return () => clearInterval(t)
  }, [onExpire])
  const mm = String(Math.floor(left / 60)).padStart(2, '0')
  const ss = String(left % 60).padStart(2, '0')
  return (
    <span role="timer" aria-label={`${mm} minutes ${ss} seconds left`}
      className={`rounded-md px-3 py-1 font-mono text-lg font-semibold ${left <= 60 ? 'bg-red-100 text-red-700' : 'bg-slate-100 text-slate-800'}`}>
      {mm}:{ss}
    </span>
  )
}
