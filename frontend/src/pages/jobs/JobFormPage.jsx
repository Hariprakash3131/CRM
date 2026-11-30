import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { createJob, getJob, updateJob } from '../../api/jobs.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import RoundsEditor from '../../components/jobs/RoundsEditor.jsx'
import Button from '../../components/ui/Button.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import TagInput from '../../components/ui/TagInput.jsx'
import TextArea from '../../components/ui/TextArea.jsx'
import { WORK_MODES } from '../../config/jobs.js'

const EMPTY = {
  title: '', description: '', skills: [], min_years: '0', max_years: '', qualification: '',
  salary_min: '', salary_max: '', location: '', work_mode: 'onsite', openings: '1',
  blind_mode: false, rounds: [],
}

const fromJob = (j) => ({
  title: j.title, description: j.description, skills: j.skills || [],
  min_years: String((j.min_exp_months || 0) / 12), max_years: j.max_exp_months == null ? '' : String(j.max_exp_months / 12),
  qualification: j.qualification || '', salary_min: j.salary_min ?? '', salary_max: j.salary_max ?? '',
  location: j.location || '', work_mode: j.work_mode, openings: String(j.openings), blind_mode: Boolean(j.blind_mode),
  rounds: (j.rounds || []).map(({ round_type, order, pass_mark, config }) => ({ round_type, order, pass_mark, config: config || {} })),
})

const num = (v) => (v === '' || v === null ? null : Number(v))

// The form works in years and rupees; the API stores months and integer rupees (CTC / year).
const toBody = (f) => ({
  title: f.title.trim(), description: f.description, skills: f.skills,
  min_exp_months: Math.round(Number(f.min_years || 0) * 12),
  max_exp_months: f.max_years === '' ? null : Math.round(Number(f.max_years) * 12),
  qualification: f.qualification, salary_min: num(f.salary_min), salary_max: num(f.salary_max),
  location: f.location, work_mode: f.work_mode, openings: Number(f.openings || 0),
  blind_mode: f.blind_mode, rounds: f.rounds,
})

// API field errors are named in months; show them on the year inputs.
const mapErrors = (fields = {}) => ({ ...fields, min_years: fields.min_exp_months, max_years: fields.max_exp_months })

export default function JobFormPage() {
  const { id } = useParams()
  const editing = Boolean(id)
  const navigate = useNavigate()
  const { notify } = useToast()
  const existing = useAsync(() => (editing ? getJob(id) : Promise.resolve(null)), [id])
  const [form, setForm] = useState(EMPTY)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (existing.data) setForm(fromJob(existing.data))
  }, [existing.data])

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e?.target ? (e.target.type === 'checkbox' ? e.target.checked : e.target.value) : e }))

  const save = async (e) => {
    e.preventDefault()
    setSaving(true)
    setErrors({})
    try {
      const job = editing ? await updateJob(id, toBody(form)) : await createJob(toBody(form))
      notify(editing ? 'Job saved' : 'Job created as a draft')
      navigate(`/app/jobs/${job.id}`)
    } catch (err) {
      setErrors(mapErrors(err.fields))
      notify(err.message, 'error')
    } finally {
      setSaving(false)
    }
  }

  if (editing && existing.loading) return <Spinner label="Loading job" />
  if (editing && existing.error) return <ErrorState error={existing.error} onRetry={existing.reload} />

  return (
    <form onSubmit={save} className="mx-auto flex max-w-3xl flex-col gap-5" noValidate>
      <PageHeader title={editing ? `Edit ${existing.data?.title || 'job'}` : 'New job'} subtitle="Saved as a draft; send it for approval from the job page" />
      <section className="grid grid-cols-1 gap-4 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-2">
        <FormInput label="Job title" required value={form.title} onChange={set('title')} error={errors.title} className="sm:col-span-2" />
        <TextArea label="Description" rows={6} value={form.description} onChange={set('description')} error={errors.description} className="sm:col-span-2" />
        <div className="sm:col-span-2">
          <TagInput label="Skills (must = required, nice = nice to have)" value={form.skills} onChange={set('skills')} error={errors.skills} />
        </div>
        <FormInput label="Minimum experience (years)" type="number" min="0" step="0.5" value={form.min_years} onChange={set('min_years')} error={errors.min_years} />
        <FormInput label="Maximum experience (years)" type="number" min="0" step="0.5" value={form.max_years} onChange={set('max_years')} error={errors.max_years} hint="Leave empty for no limit" />
        <FormInput label="Qualification" value={form.qualification} onChange={set('qualification')} error={errors.qualification} className="sm:col-span-2" />
        <FormInput label="Salary from (₹ per year, CTC)" type="number" min="0" step="10000" value={form.salary_min} onChange={set('salary_min')} error={errors.salary_min} />
        <FormInput label="Salary to (₹ per year, CTC)" type="number" min="0" step="10000" value={form.salary_max} onChange={set('salary_max')} error={errors.salary_max} />
        <FormInput label="Location" value={form.location} onChange={set('location')} error={errors.location} />
        <Select label="Work mode" options={WORK_MODES} value={form.work_mode} onChange={set('work_mode')} error={errors.work_mode} />
        <FormInput label="Openings" type="number" min="1" value={form.openings} onChange={set('openings')} error={errors.openings} />
        <label className="flex min-h-10 items-center gap-2 self-end text-sm text-slate-700">
          <input type="checkbox" checked={form.blind_mode} onChange={set('blind_mode')} />
          Blind screening (AI ignores name and college)
        </label>
      </section>
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <RoundsEditor value={form.rounds} onChange={set('rounds')} error={errors.rounds} />
      </section>
      {errors.non_field_errors && <p role="alert" className="text-sm text-red-600">{[].concat(errors.non_field_errors).join(' ')}</p>}
      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <Button variant="secondary" onClick={() => navigate(editing ? `/app/jobs/${id}` : '/app/jobs')}>Cancel</Button>
        <Button type="submit" busy={saving} disabled={!form.title.trim()}>{editing ? 'Save job' : 'Create draft'}</Button>
      </div>
    </form>
  )
}
