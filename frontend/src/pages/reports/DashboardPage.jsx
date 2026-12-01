import { useState } from 'react'
import { Link } from 'react-router-dom'
import { getOverview } from '../../api/reports.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import BarsChart from '../../components/reports/BarsChart.jsx'
import ChartCard from '../../components/reports/ChartCard.jsx'
import ExportButtons from '../../components/reports/ExportButtons.jsx'
import FilterBar, { toParams } from '../../components/reports/FilterBar.jsx'
import SimpleTable from '../../components/reports/SimpleTable.jsx'
import StatTile from '../../components/reports/StatTile.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { STAGE_LABEL, days, num, pct, rupees } from '../../config/reports.js'

const ROUND_LABELS = { screening: 'CV match', aptitude: 'Aptitude', round1: 'Round 1', round2: 'Round 2' }

// /app/dashboard (management) and /app/dashboard/me (my own numbers). Numbers come from the
// reporting views; the server narrows them to the caller's scope.
export default function DashboardPage({ mine = false }) {
  const { user } = useAuth()
  const [filters, setFilters] = useState({ preset: '' })
  const params = { ...toParams(filters), ...(mine ? { recruiter: user?.id } : {}) }
  const { data: d, loading, error, reload } = useAsync(() => getOverview(params), [JSON.stringify(params)])

  const funnel = (d?.funnel || []).map((s, i, all) => ({
    stage: STAGE_LABEL[s.stage] || s.stage,
    applications: s.applications,
    from_previous: i && all[i - 1].applications ? Math.round((s.applications / all[i - 1].applications) * 1000) / 10 : null,
  }))
  const scores = Object.entries(d?.average_scores || {}).map(([k, v]) => ({ round: ROUND_LABELS[k] || k, score: v == null ? 0 : Math.round(v * 10) / 10 }))
  const sources = (d?.top_sources || []).map((s) => ({ source: s.source, applications: s.applications, shortlisted: s.shortlisted, hires: s.hires }))

  return (
    <>
      <PageHeader
        title={mine ? 'My dashboard' : 'Dashboard'}
        subtitle={d ? `Data up to ${new Date(d.as_of).toLocaleDateString('en-IN')}${mine ? ' · your applications only' : ''}` : undefined}
        actions={!mine && <ExportButtons name="overview" filters={params} />}
      />
      <FilterBar value={filters} onChange={setFilters} />
      {loading && !d && <Spinner label="Loading dashboard" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {d && (
        <div className={`flex flex-col gap-4 ${loading ? 'opacity-60' : ''}`} aria-busy={loading}>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <StatTile label="Open jobs" icon="bi-briefcase" value={num(d.open_jobs)} hint={`${num(d.open_positions)} positions`} to="/app/jobs" />
            <StatTile label="Applications" icon="bi-inbox" value={num(d.applications)} hint={`${num(d.applications_week)} this week · ${num(d.applications_today)} today`} />
            <StatTile label="Interviews today" icon="bi-calendar-event" value={num(d.interviews_today)} to="/app/interviews" />
            <StatTile label="Joinings" icon="bi-person-check" value={num(d.joinings)} hint={`${num(d.offers?.accepted)} offers accepted`} />
            <StatTile label="Offers" icon="bi-file-earmark-text" value={num(d.offers?.sent)} hint={`sent · ${num(d.offers?.declined)} declined · ${num(d.offers?.expired)} expired`} to="/app/offers" />
            <StatTile label="Time to hire" icon="bi-hourglass-split" value={days(d.time_to_hire_days?.median)} hint={`median · average ${days(d.time_to_hire_days?.average)}`} />
            <StatTile label="Cost per hire" icon="bi-currency-rupee" value={rupees(d.cost_per_hire?.cost_per_hire)} hint={`${rupees(d.cost_per_hire?.total_cost)} total`} />
            <StatTile label="Integrity reviews waiting" icon="bi-shield-exclamation" value={num(d.integrity_flags_pending)} to="/app/proctoring/review" />
          </div>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <StatTile label="Shortlist rate" value={pct(d.shortlist_rate)} hint="of screened applications" />
            <StatTile label="Aptitude pass rate" value={pct(d.aptitude_pass_rate)} hint="of finished tests" />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <ChartCard title="Hiring funnel" subtitle="Applications that reached each stage"
              actions={<Link to="/app/dashboard/funnel" className="text-xs text-indigo-700 hover:underline">Live funnel</Link>}
              table={<SimpleTable caption="Hiring funnel" rows={funnel} columns={[{ key: 'stage', label: 'Stage' }, { key: 'applications', label: 'Applications' }, { key: 'from_previous', label: 'From previous', format: (v) => (v == null ? '–' : `${v}%`) }]} />}>
              <BarsChart data={funnel} category="stage" series={[{ key: 'applications', label: 'Applications' }]} horizontal />
            </ChartCard>
            <div className="flex flex-col gap-4">
              <ChartCard title="Average score per round" subtitle="Out of 100"
                table={<SimpleTable caption="Average score per round" rows={scores} columns={[{ key: 'round', label: 'Round' }, { key: 'score', label: 'Average' }]} />}>
                <BarsChart data={scores} category="round" series={[{ key: 'score', label: 'Average score' }]} height={220} domain={[0, 100]} />
              </ChartCard>
              <ChartCard title="Top sources" subtitle="Where applications, shortlists and hires come from"
                actions={<Link to="/app/reports/sources" className="text-xs text-indigo-700 hover:underline">Report</Link>}
                table={<SimpleTable caption="Top sources" rows={sources} columns={[{ key: 'source', label: 'Source' }, { key: 'applications', label: 'Applications' }, { key: 'shortlisted', label: 'Shortlisted' }, { key: 'hires', label: 'Hires' }]} />}>
                <BarsChart data={sources} category="source" horizontal
                  series={[{ key: 'applications', label: 'Applications' }, { key: 'shortlisted', label: 'Shortlisted' }, { key: 'hires', label: 'Hires' }]} />
              </ChartCard>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
