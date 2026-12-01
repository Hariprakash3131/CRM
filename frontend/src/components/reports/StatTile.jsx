import { Link } from 'react-router-dom'

// A single headline number (dataviz: when the job is "one number", show the number, not a chart).
export default function StatTile({ label, value, hint, to, icon }) {
  const body = (
    <>
      <p className="flex items-center gap-1.5 text-xs font-medium text-slate-500">{icon && <i className={`bi ${icon}`} aria-hidden="true" />}{label}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900 tabular-nums">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-slate-500">{hint}</p>}
    </>
  )
  const cls = 'block rounded-lg border border-slate-200 bg-white p-3'
  return to ? <Link to={to} className={`${cls} hover:border-indigo-300`}>{body}</Link> : <div className={cls}>{body}</div>
}
