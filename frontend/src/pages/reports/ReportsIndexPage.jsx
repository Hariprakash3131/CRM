import { Link } from 'react-router-dom'
import PageHeader from '../../components/ui/PageHeader.jsx'
import { REPORT_PAGES } from '../../config/reports.js'

const ICONS = {
  sources: 'bi-diagram-3', recruiters: 'bi-people', clients: 'bi-building', 'time-to-hire': 'bi-hourglass-split',
  forecast: 'bi-calendar-range', 'drop-off-risk': 'bi-exclamation-triangle', integrity: 'bi-shield-exclamation',
}

// /app/reports
export default function ReportsIndexPage() {
  return (
    <>
      <PageHeader title="Reports" subtitle="Every report has the same filters; some can be downloaded as Excel or PDF" />
      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <li><Link to="/app/dashboard/funnel" className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-300"><i className="bi bi-funnel text-xl text-indigo-600" aria-hidden="true" /><span className="font-medium">Live funnel</span></Link></li>
        {REPORT_PAGES.map((r) => (
          <li key={r.name}>
            <Link to={`/app/reports/${r.name}`} className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-300">
              <i className={`bi ${ICONS[r.name]} text-xl text-indigo-600`} aria-hidden="true" /><span className="font-medium">{r.title}</span>
            </Link>
          </li>
        ))}
      </ul>
    </>
  )
}
