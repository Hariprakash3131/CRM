import { useNavigate } from 'react-router-dom'
import { listTests } from '../../api/aptitude.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import DataTable from '../../components/ui/DataTable.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Spinner from '../../components/ui/Spinner.jsx'

export default function TestListPage() {
  const { can } = useAuth()
  const navigate = useNavigate()
  const { data, loading, error, reload } = useAsync(() => listTests({ page_size: 100 }), [])
  const columns = [
    { key: 'name', label: 'Test', primary: true },
    { key: 'question_count', label: 'Questions' },
    { key: 'duration_min', label: 'Minutes' },
    { key: 'pass_percent', label: 'Pass mark', render: (t) => `${t.pass_percent}%` },
    { key: 'topics', label: 'Topics', render: (t) => (t.topics || []).join(', ') || 'All' },
    { key: 'is_active', label: 'Status', render: (t) => <Badge tone={t.is_active ? 'green' : 'gray'}>{t.is_active ? 'Active' : 'Inactive'}</Badge> },
  ]
  return (
    <>
      <PageHeader title="Aptitude tests" subtitle="Random paper per candidate, proctored, auto-marked"
        actions={can('aptitude.create') && <Button icon="bi-plus-lg" onClick={() => navigate('/app/aptitude/tests/new')}>New test</Button>} />
      {loading && <Spinner label="Loading tests" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-ui-checks" title="No tests yet" />}
      {data && data.results.length > 0 && <DataTable columns={columns} rows={data.results} onRowClick={(t) => navigate(`/app/aptitude/tests/${t.id}`)} />}
    </>
  )
}
