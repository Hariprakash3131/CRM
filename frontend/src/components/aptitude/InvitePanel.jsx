import { useState } from 'react'
import { inviteToTest } from '../../api/aptitude.js'
import { listApplications, listJobs } from '../../api/jobs.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../toast/useToast.js'
import Button from '../ui/Button.jsx'
import Select from '../ui/Select.jsx'
import Spinner from '../ui/Spinner.jsx'

// Invite shortlisted candidates of a job. The API sends the test link by email / WhatsApp.
export default function InvitePanel({ test }) {
  const { notify } = useToast()
  const [jobId, setJobId] = useState(test.job ? String(test.job) : '')
  const jobs = useAsync(() => (test.job ? Promise.resolve(null) : listJobs({ status: 'open', page_size: 100 })), [test.job])
  const apps = useAsync(() => (jobId ? listApplications({ job: jobId, status: 'shortlisted', page_size: 100 }) : Promise.resolve(null)), [jobId])
  const [picked, setPicked] = useState([])
  const [busy, setBusy] = useState(false)
  const [results, setResults] = useState(null)

  const send = async () => {
    setBusy(true)
    try {
      const res = await inviteToTest(test.id, picked)
      setResults(res)
      const ok = res.filter((r) => !r.error).length
      notify(`${ok} invitation${ok === 1 ? '' : 's'} sent`, ok ? 'success' : 'error')
      setPicked([])
      apps.reload()
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }
  const name = (id) => apps.data?.results.find((a) => a.id === id)?.candidate_name || `Application ${id}`

  return (
    <section className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="font-semibold text-slate-900">Invite shortlisted candidates</h2>
      {!test.job && jobs.data && (
        <Select label="Job" value={jobId} onChange={(e) => { setJobId(e.target.value); setPicked([]); setResults(null) }}
          options={[{ value: '', label: 'Choose a job' }, ...jobs.data.results.map((j) => ({ value: String(j.id), label: j.title }))]} />
      )}
      {apps.loading && jobId && <Spinner label="Loading shortlisted candidates" />}
      {apps.data && apps.data.results.length === 0 && <p className="text-sm text-slate-500">No shortlisted candidates for this job.</p>}
      {apps.data && apps.data.results.length > 0 && (
        <ul className="flex flex-col gap-1">
          {apps.data.results.map((a) => (
            <li key={a.id}>
              <label className="flex min-h-10 items-center gap-2 text-sm">
                <input type="checkbox" className="h-5 w-5" checked={picked.includes(a.id)}
                  onChange={() => setPicked((p) => (p.includes(a.id) ? p.filter((x) => x !== a.id) : [...p, a.id]))} />
                {a.candidate_name}
              </label>
            </li>
          ))}
        </ul>
      )}
      <Button icon="bi-send" className="self-start" busy={busy} disabled={!picked.length} onClick={send}>
        Send test link{picked.length > 1 ? `s (${picked.length})` : ''}
      </Button>
      {results && (
        <ul className="text-sm" aria-live="polite">
          {results.map((r) => (
            <li key={r.application} className={r.error ? 'text-red-700' : 'text-emerald-700'}>
              {name(r.application)}: {r.error || `invited, link valid until ${new Date(r.expires_at).toLocaleString('en-IN')}`}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
