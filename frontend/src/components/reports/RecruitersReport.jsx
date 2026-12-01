import { getRecruiters } from '../../api/reports.js'
import useAsync from '../../hooks/useAsync.js'
import BarsChart from './BarsChart.jsx'
import ChartCard from './ChartCard.jsx'
import SimpleTable from './SimpleTable.jsx'
import EmptyState from '../ui/EmptyState.jsx'
import ErrorState from '../ui/ErrorState.jsx'
import Spinner from '../ui/Spinner.jsx'
import { days, pct } from '../../config/reports.js'

export default function RecruitersReport({ params }) {
  const { data, loading, error, reload } = useAsync(() => getRecruiters(params), [JSON.stringify(params)])
  if (loading && !data) return <Spinner label="Loading recruiters" />
  if (error) return <ErrorState error={error} onRetry={reload} />
  if (!data.length) return <EmptyState icon="bi-people" title="No recruiter activity in this period" />
  // several people can share a display name; keep them apart on the chart axis
  const rows = data.map((r) => ({ ...r, who: data.filter((x) => x.recruiter === r.recruiter).length > 1 ? `${r.recruiter} #${r.recruiter_id}` : r.recruiter }))
  return (
    <div className="flex flex-col gap-4">
      <ChartCard title="Recruiter performance" subtitle="Applications they own, shortlists and hires"
        table={<SimpleTable caption="Recruiters" rows={rows} columns={[
          { key: 'who', label: 'Recruiter' }, { key: 'jobs_owned', label: 'Jobs' }, { key: 'applications', label: 'Applications' },
          { key: 'shortlisted', label: 'Shortlisted' }, { key: 'hires', label: 'Hires' }, { key: 'shortlist_rate', label: 'Shortlist rate', format: pct },
          { key: 'avg_time_to_hire_days', label: 'Avg time to hire', format: days },
        ]} />}>
        <BarsChart data={rows} category="who" horizontal series={[{ key: 'applications', label: 'Applications' }, { key: 'shortlisted', label: 'Shortlisted' }, { key: 'hires', label: 'Hires' }]} />
      </ChartCard>
      <section className="overflow-x-auto rounded-lg border border-slate-200 bg-white p-4">
        <SimpleTable caption="Recruiter details" rows={rows} columns={[
          { key: 'who', label: 'Recruiter' }, { key: 'jobs_owned', label: 'Jobs' }, { key: 'shortlist_rate', label: 'Shortlist rate', format: pct },
          { key: 'avg_time_to_hire_days', label: 'Avg time to hire', format: days },
        ]} />
      </section>
    </div>
  )
}
