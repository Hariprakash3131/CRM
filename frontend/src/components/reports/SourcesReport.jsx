import { getSources } from '../../api/reports.js'
import useAsync from '../../hooks/useAsync.js'
import BarsChart from './BarsChart.jsx'
import ChartCard from './ChartCard.jsx'
import SimpleTable from './SimpleTable.jsx'
import EmptyState from '../ui/EmptyState.jsx'
import ErrorState from '../ui/ErrorState.jsx'
import Spinner from '../ui/Spinner.jsx'
import { pct } from '../../config/reports.js'

export default function SourcesReport({ params }) {
  const { data, loading, error, reload } = useAsync(() => getSources(params), [JSON.stringify(params)])
  if (loading && !data) return <Spinner label="Loading sources" />
  if (error) return <ErrorState error={error} onRetry={reload} />
  if (!data.length) return <EmptyState icon="bi-diagram-3" title="No applications in this period" />
  const rows = data.map((s) => ({ ...s }))
  return (
    <div className="flex flex-col gap-4">
      <ChartCard title="Applications, shortlists and hires by source"
        table={<SimpleTable caption="Sources" rows={rows} columns={[
          { key: 'source', label: 'Source' }, { key: 'applications', label: 'Applications' }, { key: 'shortlisted', label: 'Shortlisted' },
          { key: 'hires', label: 'Hires' }, { key: 'shortlist_rate', label: 'Shortlist rate', format: pct },
        ]} />}>
        <BarsChart data={rows} category="source" horizontal series={[{ key: 'applications', label: 'Applications' }, { key: 'shortlisted', label: 'Shortlisted' }, { key: 'hires', label: 'Hires' }]} />
      </ChartCard>
      <ChartCard title="Shortlist rate by source" subtitle="Share of applications that were shortlisted"
        table={<SimpleTable caption="Shortlist rate" rows={rows} columns={[{ key: 'source', label: 'Source' }, { key: 'shortlist_rate', label: 'Shortlist rate', format: pct }]} />}>
        <BarsChart data={rows} category="source" horizontal series={[{ key: 'shortlist_rate', label: 'Shortlist rate' }]} format={(v) => `${Math.round(v)}%`} domain={[0, 100]} />
      </ChartCard>
    </div>
  )
}
