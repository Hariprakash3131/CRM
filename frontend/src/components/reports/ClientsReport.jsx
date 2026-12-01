import { useState } from 'react'
import { getOverview, listClients } from '../../api/reports.js'
import useAsync from '../../hooks/useAsync.js'
import BarsChart from './BarsChart.jsx'
import ChartCard from './ChartCard.jsx'
import SimpleTable from './SimpleTable.jsx'
import StatTile from './StatTile.jsx'
import EmptyState from '../ui/EmptyState.jsx'
import ErrorState from '../ui/ErrorState.jsx'
import Select from '../ui/Select.jsx'
import Spinner from '../ui/Spinner.jsx'
import { STAGE_LABEL, days, num } from '../../config/reports.js'

// One agency client's numbers: its jobs' funnel, offers, joinings and time to hire.
export default function ClientsReport({ params }) {
  const clients = useAsync(() => listClients(), [])
  const [picked, setPicked] = useState('')
  const client = picked || (clients.data?.results?.[0] ? String(clients.data.results[0].id) : '')
  const overview = useAsync(() => (client ? getOverview({ ...params, client }) : Promise.resolve(null)), [client, JSON.stringify(params)])

  if (clients.loading) return <Spinner label="Loading clients" />
  if (clients.error) return <ErrorState error={clients.error} onRetry={clients.reload} />
  if (!clients.data.results.length) return <EmptyState icon="bi-building" title="No agency clients yet" />
  const d = overview.data
  const funnel = (d?.funnel || []).filter((s) => s.applications > 0).map((s) => ({ stage: STAGE_LABEL[s.stage] || s.stage, applications: s.applications }))
  return (
    <div className="flex flex-col gap-4">
      <Select label="Client" className="max-w-sm" value={client} onChange={(e) => setPicked(e.target.value)}
        options={clients.data.results.map((c) => ({ value: String(c.id), label: c.name }))} />
      {overview.loading && <Spinner label="Loading client numbers" />}
      {overview.error && <ErrorState error={overview.error} onRetry={overview.reload} />}
      {d && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <StatTile label="Open jobs" value={num(d.open_jobs)} hint={`${num(d.open_positions)} positions`} />
            <StatTile label="Applications" value={num(d.applications)} />
            <StatTile label="Offers sent" value={num(d.offers?.sent)} hint={`${num(d.offers?.accepted)} accepted`} />
            <StatTile label="Joinings" value={num(d.joinings)} hint={`median ${days(d.time_to_hire_days?.median)} to hire`} />
          </div>
          {funnel.length === 0 ? <EmptyState icon="bi-funnel" title="No applications for this client in this period" /> : (
            <ChartCard title="Funnel for this client's jobs"
              table={<SimpleTable caption="Client funnel" rows={funnel} columns={[{ key: 'stage', label: 'Stage' }, { key: 'applications', label: 'Applications' }]} />}>
              <BarsChart data={funnel} category="stage" series={[{ key: 'applications', label: 'Applications' }]} horizontal />
            </ChartCard>
          )}
        </>
      )}
    </div>
  )
}
