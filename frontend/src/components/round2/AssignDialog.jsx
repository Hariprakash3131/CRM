import { useState } from 'react'
import { assignRound2, listAssessments } from '../../api/round2.js'
import { listApplications, listJobs } from '../../api/jobs.js'
import useAsync from '../../hooks/useAsync.js'
import Button from '../ui/Button.jsx'
import Modal from '../ui/Modal.jsx'
import Select from '../ui/Select.jsx'

// Assign a Round 2 assessment to a candidate who passed Round 1 (the API checks this too).
export default function AssignDialog({ onAssigned, onClose }) {
  const jobs = useAsync(() => listJobs({ status: 'open', page_size: 100 }), [])
  const assessments = useAsync(() => listAssessments({ is_active: true, page_size: 100 }), [])
  const [job, setJob] = useState('')
  const apps = useAsync(() => (job ? listApplications({ job, status: 'round1_passed', page_size: 100 }) : Promise.resolve(null)), [job])
  const [application, setApplication] = useState('')
  const [assessment, setAssessment] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const assign = async () => {
    setBusy(true)
    setError('')
    try {
      onAssigned(await assignRound2(Number(application), Number(assessment)))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  const opts = (list, label, value, text) => [{ value: '', label }, ...(list || []).map((x) => ({ value: String(x[value]), label: text(x) }))]
  return (
    <Modal open title="Assign a Round 2 test" onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button busy={busy} disabled={!application || !assessment} onClick={assign}>Assign</Button></>}>
      <div className="flex flex-col gap-3">
        <Select label="Job" value={job} onChange={(e) => { setJob(e.target.value); setApplication('') }} options={opts(jobs.data?.results, 'Choose a job', 'id', (j) => j.title)} />
        {job && apps.data && apps.data.results.length === 0 && <p className="text-sm text-slate-500">Nobody has passed Round 1 for this job yet.</p>}
        {job && apps.data?.results.length > 0 && (
          <Select label="Candidate (passed Round 1)" value={application} onChange={(e) => setApplication(e.target.value)} options={opts(apps.data.results, 'Choose a candidate', 'id', (a) => a.candidate_name)} />
        )}
        <Select label="Assessment" value={assessment} onChange={(e) => setAssessment(e.target.value)}
          options={opts((assessments.data?.results || []).filter((a) => a.task_count > 0), 'Choose an assessment', 'id', (a) => `${a.title} (${a.task_count} tasks)`)} />
        {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      </div>
    </Modal>
  )
}
