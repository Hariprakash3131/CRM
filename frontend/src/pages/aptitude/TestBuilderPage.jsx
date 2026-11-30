import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { createTest, getTest, updateTest } from '../../api/aptitude.js'
import { listJobs } from '../../api/jobs.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import InvitePanel from '../../components/aptitude/InvitePanel.jsx'
import Button from '../../components/ui/Button.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import TagInput from '../../components/ui/TagInput.jsx'

const EMPTY = { name: '', job: '', duration_min: 30, easy: 4, medium: 4, hard: 2, topics: [], pass_percent: 50, validity_hours: 72, is_active: true }

const fromTest = (t) => ({
  name: t.name, job: t.job ? String(t.job) : '', duration_min: t.duration_min,
  easy: t.counts_by_difficulty?.easy ?? 0, medium: t.counts_by_difficulty?.medium ?? 0, hard: t.counts_by_difficulty?.hard ?? 0,
  topics: (t.topics || []).map((name) => ({ name, required: true })), pass_percent: t.pass_percent,
  validity_hours: t.validity_hours, is_active: t.is_active,
})

const toBody = (f) => ({
  name: f.name.trim(), job: f.job ? Number(f.job) : null, duration_min: Number(f.duration_min),
  counts_by_difficulty: { easy: Number(f.easy), medium: Number(f.medium), hard: Number(f.hard) },
  topics: f.topics.map((t) => t.name), pass_percent: Number(f.pass_percent),
  validity_hours: Number(f.validity_hours), is_active: f.is_active,
})

// /app/aptitude/tests/new and /app/aptitude/tests/:id
export default function TestBuilderPage() {
  const { id } = useParams()
  const editing = Boolean(id)
  const navigate = useNavigate()
  const { can } = useAuth()
  const { notify } = useToast()
  const existing = useAsync(() => (editing ? getTest(id) : Promise.resolve(null)), [id])
  const jobs = useAsync(() => listJobs({ page_size: 100 }), [])
  const [f, setF] = useState(EMPTY)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const writable = can(editing ? 'aptitude.update' : 'aptitude.create')

  useEffect(() => {
    if (existing.data) setF(fromTest(existing.data))
  }, [existing.data])
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e?.target ? (e.target.type === 'checkbox' ? e.target.checked : e.target.value) : e }))

  const save = async (e) => {
    e.preventDefault()
    setSaving(true)
    setErrors({})
    try {
      const t = editing ? await updateTest(id, toBody(f)) : await createTest(toBody(f))
      notify('Test saved')
      if (editing) existing.reload()
      else navigate(`/app/aptitude/tests/${t.id}`, { replace: true })
    } catch (err) {
      setErrors(err.fields || {})
      notify(err.message, 'error')
    } finally {
      setSaving(false)
    }
  }

  if (editing && existing.loading) return <Spinner label="Loading test" />
  if (editing && existing.error) return <ErrorState error={existing.error} onRetry={existing.reload} />
  const total = Number(f.easy) + Number(f.medium) + Number(f.hard)

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <PageHeader title={editing ? existing.data.name : 'New aptitude test'} subtitle="Each candidate gets different questions in a different order" />
      <form onSubmit={save} noValidate className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-4">
        <fieldset disabled={!writable} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormInput label="Test name" value={f.name} onChange={set('name')} error={errors.name} className="sm:col-span-2" />
          <Select label="Job (optional)" value={f.job} onChange={set('job')} error={errors.job}
            options={[{ value: '', label: 'Any job' }, ...(jobs.data?.results || []).map((j) => ({ value: String(j.id), label: j.title }))]} />
          <FormInput label="Duration (minutes)" type="number" min="5" max="240" value={f.duration_min} onChange={set('duration_min')} error={errors.duration_min} />
          <div className="sm:col-span-2">
            <p className="mb-1 text-sm font-medium text-slate-700">Questions per difficulty ({total} in total)</p>
            <div className="grid grid-cols-3 gap-3">
              <FormInput label="Easy" type="number" min="0" value={f.easy} onChange={set('easy')} />
              <FormInput label="Medium" type="number" min="0" value={f.medium} onChange={set('medium')} />
              <FormInput label="Hard" type="number" min="0" value={f.hard} onChange={set('hard')} />
            </div>
            {errors.counts_by_difficulty && <p className="mt-1 text-xs text-red-600">{[].concat(errors.counts_by_difficulty).join(' ')}</p>}
          </div>
          <div className="sm:col-span-2">
            <TagInput label="Topics (empty = all topics)" value={f.topics} onChange={set('topics')} withRequired={false} error={errors.topics} />
          </div>
          <FormInput label="Pass mark (%)" type="number" min="0" max="100" value={f.pass_percent} onChange={set('pass_percent')} error={errors.pass_percent}
            hint="Above this and a cleared review moves the candidate to Round 1" />
          <FormInput label="Link valid for (hours)" type="number" min="1" value={f.validity_hours} onChange={set('validity_hours')} error={errors.validity_hours} />
          <label className="flex min-h-10 items-center gap-2 text-sm"><input type="checkbox" checked={f.is_active} onChange={set('is_active')} />Active</label>
        </fieldset>
        {writable && (
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button variant="secondary" onClick={() => navigate('/app/aptitude/tests')}>Back</Button>
            <Button type="submit" busy={saving} disabled={!f.name.trim() || total < 1}>{editing ? 'Save test' : 'Create test'}</Button>
          </div>
        )}
      </form>
      {editing && can('aptitude.update') && existing.data.is_active && <InvitePanel test={existing.data} />}
    </div>
  )
}
