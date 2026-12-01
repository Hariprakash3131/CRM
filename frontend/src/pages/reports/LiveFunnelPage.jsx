import { useEffect, useState } from 'react'
import { getFunnel } from '../../api/reports.js'
import useAsync from '../../hooks/useAsync.js'
import BarsChart from '../../components/reports/BarsChart.jsx'
import ChartCard from '../../components/reports/ChartCard.jsx'
import ExportButtons from '../../components/reports/ExportButtons.jsx'
import FilterBar, { toParams } from '../../components/reports/FilterBar.jsx'
import SimpleTable from '../../components/reports/SimpleTable.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { STAGE_LABEL } from '../../config/reports.js'

export const REFRESH_MS = 60000

// /app/dashboard/funnel — the funnel on its own, refreshed every minute, with stage-to-stage
// conversion so a drop is easy to spot.
export default function LiveFunnelPage() {
  const [filters, setFilters] = useState({ preset: '' })
  const params = toParams(filters)
  const { data, loading, error, reload } = useAsync(() => getFunnel(params), [JSON.stringify(params)])
  const [updated, setUpdated] = useState(null)
  useEffect(() => {
    if (data) setUpdated(new Date())
  }, [data])
  useEffect(() => {
    const t = setInterval(reload, REFRESH_MS)
    return () => clearInterval(t)
  }, [reload])

  const rows = (data || []).map((s, i, all) => ({
    stage: STAGE_LABEL[s.stage] || s.stage,
    applications: s.applications,
    conversion: i && all[i - 1].applications ? Math.round((s.applications / all[i - 1].applications) * 1000) / 10 : null,
    of_all: all[0]?.applications ? Math.round((s.applications / all[0].applications) * 1000) / 10 : null,
  }))
  const biggestDrop = rows.slice(1).reduce((worst, r) => (r.conversion != null && (worst == null || r.conversion < worst.conversion) ? r : worst), null)

  return (
    <>
      <PageHeader title="Live funnel" subtitle={updated ? `Updated ${updated.toLocaleTimeString('en-IN')} · refreshes every minute` : undefined}
        actions={<ExportButtons name="funnel" filters={params} />} />
      <FilterBar value={filters} onChange={setFilters} />
      {loading && !data && <Spinner label="Loading funnel" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && rows[0]?.applications === 0 && <EmptyState icon="bi-funnel" title="No applications in this period" />}
      {data && rows[0]?.applications > 0 && (
        <>
          {biggestDrop && (
            <p className="mb-3 rounded-md bg-amber-50 p-3 text-sm text-amber-900">
              <i className="bi bi-exclamation-triangle mr-1" aria-hidden="true" />Biggest drop: only {biggestDrop.conversion}% move on to <b>{biggestDrop.stage}</b>.
            </p>
          )}
          <ChartCard title="Applications reaching each stage"
            table={<SimpleTable caption="Funnel" rows={rows} columns={[
              { key: 'stage', label: 'Stage' }, { key: 'applications', label: 'Applications' },
              { key: 'conversion', label: 'From previous', format: (v) => (v == null ? '–' : `${v}%`) },
              { key: 'of_all', label: 'Of all', format: (v) => (v == null ? '–' : `${v}%`) },
            ]} />}>
            <BarsChart data={rows} category="stage" series={[{ key: 'applications', label: 'Applications' }]} horizontal />
          </ChartCard>
        </>
      )}
    </>
  )
}
