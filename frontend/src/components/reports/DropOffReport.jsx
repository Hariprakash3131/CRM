import { useState } from 'react'
import { Link } from 'react-router-dom'
import { getDropOffRisk } from '../../api/reports.js'
import useAsync from '../../hooks/useAsync.js'
import Badge from '../ui/Badge.jsx'
import EmptyState from '../ui/EmptyState.jsx'
import ErrorState from '../ui/ErrorState.jsx'
import Select from '../ui/Select.jsx'
import Spinner from '../ui/Spinner.jsx'
import { statusLabel } from '../ui/StatusBadge.jsx'

// Status colours always come with an icon and a word (never colour alone).
const RISK = {
  high: { tone: 'red', icon: 'bi-exclamation-octagon', label: 'High' },
  medium: { tone: 'amber', icon: 'bi-exclamation-triangle', label: 'Medium' },
}

export default function DropOffReport({ params }) {
  const { data, loading, error, reload } = useAsync(() => getDropOffRisk(params), [JSON.stringify(params)])
  const [level, setLevel] = useState('')
  if (loading && !data) return <Spinner label="Loading drop-off risk" />
  if (error) return <ErrorState error={error} onRetry={reload} />
  const rows = data.applications.filter((a) => !level || a.risk === level)
  return (
    <div className="flex flex-col gap-4">
      <p className="rounded-md bg-slate-100 p-3 text-sm text-slate-700"><i className="bi bi-info-circle mr-1" aria-hidden="true" />Rule: {data.rule}</p>
      <div className="flex flex-wrap items-end gap-3">
        <Badge tone="red"><i className="bi bi-exclamation-octagon mr-1" aria-hidden="true" />{data.high} high</Badge>
        <Badge tone="amber"><i className="bi bi-exclamation-triangle mr-1" aria-hidden="true" />{data.medium} medium</Badge>
        <Select aria-label="Risk level" className="ml-auto w-40" value={level} onChange={(e) => setLevel(e.target.value)}
          options={[{ value: '', label: 'All' }, { value: 'high', label: 'High only' }, { value: 'medium', label: 'Medium only' }]} />
      </div>
      {rows.length === 0 ? <EmptyState icon="bi-check2-circle" title="Nobody is waiting too long" /> : (
        <ul className="flex flex-col gap-2">
          {rows.map((a) => {
            const r = RISK[a.risk] || RISK.medium
            return (
              <li key={a.application_id} className="flex flex-col items-start gap-1 rounded-lg border border-slate-200 bg-white p-3 text-sm sm:flex-row sm:items-center sm:justify-between">
                <span className="min-w-0">
                  <Link to={`/app/hr-interview/${a.application_id}`} className="font-medium text-indigo-700 hover:underline">Application #{a.application_id}</Link>
                  <span className="text-slate-600"> · {statusLabel(a.status)} · {a.why}</span>
                </span>
                <Badge tone={r.tone}><i className={`bi ${r.icon} mr-1`} aria-hidden="true" />{r.label}</Badge>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
