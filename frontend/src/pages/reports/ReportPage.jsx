import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import ClientsReport from '../../components/reports/ClientsReport.jsx'
import DropOffReport from '../../components/reports/DropOffReport.jsx'
import ExportButtons from '../../components/reports/ExportButtons.jsx'
import FilterBar, { toParams } from '../../components/reports/FilterBar.jsx'
import ForecastReport from '../../components/reports/ForecastReport.jsx'
import HireCostReport from '../../components/reports/HireCostReport.jsx'
import IntegrityReport from '../../components/reports/IntegrityReport.jsx'
import RecruitersReport from '../../components/reports/RecruitersReport.jsx'
import SourcesReport from '../../components/reports/SourcesReport.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import { EXPORTABLE, REPORT_PAGES } from '../../config/reports.js'

const BODIES = {
  sources: SourcesReport,
  recruiters: RecruitersReport,
  clients: ClientsReport,
  'time-to-hire': HireCostReport,
  forecast: ForecastReport,
  'drop-off-risk': DropOffReport,
  integrity: IntegrityReport,
}
// which filter dimensions make sense per report
const FILTERS = { clients: ['job', 'source'], forecast: ['job', 'client'], integrity: ['job'] }

// /app/reports/:name — one report with the shared filter row and (where offered) export.
export default function ReportPage() {
  const { name } = useParams()
  const [filters, setFilters] = useState({ preset: '' })
  const meta = REPORT_PAGES.find((r) => r.name === name)
  const Body = BODIES[name]
  if (!meta || !Body) return <ErrorState error={{ message: 'There is no report with that name.' }} />
  const params = toParams(filters)
  return (
    <>
      <PageHeader title={meta.title}
        subtitle={<Link to="/app/reports" className="text-indigo-700 hover:underline">All reports</Link>}
        actions={EXPORTABLE.includes(name) && <ExportButtons name={name} filters={params} />} />
      <FilterBar value={filters} onChange={setFilters} show={FILTERS[name] || ['job', 'client', 'source']} />
      <Body key={name} params={params} />
    </>
  )
}
