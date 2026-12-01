import { listJobs } from '../../api/jobs.js'
import { listClients, listSourcesForFilter } from '../../api/reports.js'
import useAsync from '../../hooks/useAsync.js'
import FormInput from '../ui/FormInput.jsx'
import Select from '../ui/Select.jsx'

const pad = (n) => String(n).padStart(2, '0')
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
export const PRESETS = [
  { value: '', label: 'All time' },
  { value: '7', label: 'Last 7 days' },
  { value: '30', label: 'Last 30 days' },
  { value: '90', label: 'Last 90 days' },
  { value: 'custom', label: 'Custom dates' },
]
export function presetRange(preset) {
  if (!preset || preset === 'custom') return {}
  const to = new Date()
  const from = new Date()
  from.setDate(from.getDate() - Number(preset) + 1)
  return { date_from: iso(from), date_to: iso(to) }
}

// One row of filters above the charts (dataviz: filters live together, above the plots).
// value: { preset, date_from, date_to, job, client, source }; which dimensions show is up to the page.
export default function FilterBar({ value, onChange, show = ['job', 'client', 'source'] }) {
  const jobs = useAsync(() => (show.includes('job') ? listJobs({ page_size: 100 }) : Promise.resolve(null)), [])
  const clients = useAsync(() => (show.includes('client') ? listClients().catch(() => ({ results: [] })) : Promise.resolve(null)), [])
  const sources = useAsync(() => (show.includes('source') ? listSourcesForFilter().catch(() => ({ results: [] })) : Promise.resolve(null)), [])
  const set = (patch) => onChange({ ...value, ...patch })
  const opts = (list, all, label) => [{ value: '', label: all }, ...(list || []).map((x) => ({ value: String(x.id), label: label(x) }))]

  return (
    <div className="mb-4 grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-white p-3 sm:grid-cols-2 lg:grid-cols-5" role="group" aria-label="Filters">
      <Select aria-label="Period" options={PRESETS} value={value.preset || ''}
        onChange={(e) => set({ preset: e.target.value, ...(e.target.value === 'custom' ? {} : presetRange(e.target.value)), ...(e.target.value === '' ? { date_from: '', date_to: '' } : {}) })} />
      {value.preset === 'custom' && (
        <div className="grid grid-cols-2 gap-2 sm:col-span-2 lg:col-span-2">
          <FormInput aria-label="From" type="date" value={value.date_from || ''} onChange={(e) => set({ date_from: e.target.value })} />
          <FormInput aria-label="To" type="date" value={value.date_to || ''} onChange={(e) => set({ date_to: e.target.value })} />
        </div>
      )}
      {show.includes('job') && <Select aria-label="Job" value={value.job || ''} onChange={(e) => set({ job: e.target.value })} options={opts(jobs.data?.results, 'All jobs', (j) => j.title)} />}
      {show.includes('client') && clients.data?.results?.length > 0 && (
        <Select aria-label="Client" value={value.client || ''} onChange={(e) => set({ client: e.target.value })} options={opts(clients.data.results, 'All clients', (c) => c.name)} />
      )}
      {show.includes('source') && <Select aria-label="Source" value={value.source || ''} onChange={(e) => set({ source: e.target.value })} options={opts(sources.data?.results, 'All sources', (s) => s.name)} />}
    </div>
  )
}

// The API filter object from the bar's value.
export const toParams = (v) => ({
  date_from: v.date_from || undefined, date_to: v.date_to || undefined, job: v.job || undefined,
  client: v.client || undefined, source: v.source || undefined, recruiter: v.recruiter || undefined,
})
