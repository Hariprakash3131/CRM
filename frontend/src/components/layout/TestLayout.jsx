import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Outlet, useParams } from 'react-router-dom'
import TestSessionContext from '../../proctoring/TestSessionContext.js'
import { stopStream } from '../../proctoring/media.js'

// Candidate test pages (/portal/tests/:token/*). The invite token is the key, so no login.
// Keeps the camera and screen streams alive between the pre-check and the test itself.
export default function TestLayout() {
  const { token } = useParams()
  const [streams, setStreamsState] = useState({ cam: null, screen: null })
  const ref = useRef(streams)
  ref.current = streams

  const setStreams = useCallback((cam, screen) => setStreamsState({ cam, screen }), [])
  const clearStreams = useCallback(() => {
    stopStream(ref.current.cam)
    stopStream(ref.current.screen)
    setStreamsState({ cam: null, screen: null })
  }, [])
  useEffect(() => () => {
    stopStream(ref.current.cam)
    stopStream(ref.current.screen)
  }, [])

  const value = useMemo(
    () => ({ token, camStream: streams.cam, screenStream: streams.screen, setStreams, clearStreams }),
    [token, streams, setStreams, clearStreams],
  )
  return (
    <TestSessionContext.Provider value={value}>
      <div className="flex min-h-screen flex-col bg-slate-50">
        <header className="flex h-12 items-center border-b border-slate-200 bg-white px-4 text-sm font-semibold text-indigo-700">
          <i className="bi bi-shield-check mr-2" aria-hidden="true" /> Proctored test
        </header>
        <main className="flex flex-1 justify-center px-3 py-6">
          <Outlet />
        </main>
      </div>
    </TestSessionContext.Provider>
  )
}
