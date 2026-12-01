import { getCostPerHire, getTimeToHire } from '../../api/reports.js'
import useAsync from '../../hooks/useAsync.js'
import ChartCard from './ChartCard.jsx'
import SimpleTable from './SimpleTable.jsx'
import StatTile from './StatTile.jsx'
import BarsChart from './BarsChart.jsx'
import ErrorState from '../ui/ErrorState.jsx'
import Spinner from '../ui/Spinner.jsx'
import { days, num, rupees } from '../../config/reports.js'

export default function HireCostReport({ params }) {
  const key = JSON.stringify(params)
  const tth = useAsync(() => getTimeToHire(params), [key])
  const cph = useAsync(() => getCostPerHire(params), [key])
  if ((tth.loading && !tth.data) || (cph.loading && !cph.data)) return <Spinner label="Loading time and cost" />
  if (tth.error || cph.error) return <ErrorState error={tth.error || cph.error} onRetry={() => { tth.reload(); cph.reload() }} />
  const jobs = cph.data.jobs.filter((j) => j.total_cost > 0 || j.hires > 0)
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatTile label="Hires" value={num(tth.data.hires)} />
        <StatTile label="Time to hire (median)" value={days(tth.data.median)} hint={`average ${days(tth.data.average)}`} />
        <StatTile label="Cost per hire" value={rupees(cph.data.cost_per_hire)} />
        <StatTile label="Total hiring cost" value={rupees(cph.data.total_cost)} />
      </div>
      <ChartCard title="Hiring cost per job" subtitle="Rupees spent on each job (job boards, agencies, tests)"
        table={<SimpleTable caption="Cost per job" rows={jobs} columns={[
          { key: 'job', label: 'Job' }, { key: 'total_cost', label: 'Total cost', format: rupees }, { key: 'hires', label: 'Hires' },
          { key: 'cost_per_hire', label: 'Cost per hire', format: rupees },
        ]} />}>
        {jobs.length ? <BarsChart data={jobs} category="job" horizontal series={[{ key: 'total_cost', label: 'Total cost' }]} format={rupees} />
          : <p className="text-sm text-slate-500">No hiring costs recorded in this period.</p>}
      </ChartCard>
    </div>
  )
}
