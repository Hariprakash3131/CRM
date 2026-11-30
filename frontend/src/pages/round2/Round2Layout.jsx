import { useCallback, useEffect, useState } from 'react'
import { Link, Outlet, useParams } from 'react-router-dom'
import { finishRound2, getMyRound2, logEvent } from '../../api/round2.js'
import useAsync from '../../hooks/useAsync.js'
import ErrorState from '../../components/ui/ErrorState.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import Timer from '../../components/ui/Timer.jsx'
import { watchRound2 } from '../../round2/integrity.js'

// /portal/round2/:id/* — loads the test once for all its pages; owns the timer, finishing
// and the integrity log. Pages get { test, setTest, reload, finish } via useOutletContext.
export default function Round2Layout() {
  const { id } = useParams()
  const { data, loading, error, reload } = useAsync(() => getMyRound2(id), [id])
  const [test, setTest] = useState(null)
  const [finishing, setFinishing] = useState(false)
  useEffect(() => {
    if (data) setTest(data)
  }, [data])
  const live = test?.status === 'in_progress'

  useEffect(() => {
    if (!live) return undefined
    return watchRound2((kind, detail) => logEvent(id, kind, detail).catch(() => {}))
  }, [live, id])

  const finish = useCallback(async () => {
    setFinishing(true)
    try {
      setTest(await finishRound2(id))
    } catch (err) {
      if (err.code === 'not_in_progress') setTest(await getMyRound2(id))
      else throw err
    } finally {
      setFinishing(false)
    }
  }, [id])

  if (loading && !test) return <Spinner label="Loading your Round 2 test" />
  if (error) return <ErrorState error={error} onRetry={reload} />
  if (!test) return null
  return (
    <div className="flex flex-col gap-4">
      <header className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-3">
        <div className="min-w-0">
          <Link to={`/portal/round2/${id}`} className="font-semibold break-words text-slate-900 hover:text-indigo-700">{test.title}</Link>
          <p className="text-xs text-slate-500">Round 2 · {test.duration_min} minutes</p>
        </div>
        {live && test.seconds_left != null && <Timer seconds={test.seconds_left} onExpire={finish} />}
      </header>
      {finishing ? <Spinner label="Finishing your test" /> : <Outlet context={{ test, setTest, reload, finish }} />}
    </div>
  )
}
