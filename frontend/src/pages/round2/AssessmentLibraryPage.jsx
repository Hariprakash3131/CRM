import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { createAssessment, listAssessments } from '../../api/round2.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import AssessmentDialog from '../../components/round2/AssessmentDialog.jsx'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import DataTable from '../../components/ui/DataTable.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Spinner from '../../components/ui/Spinner.jsx'

// /app/assessments — Round 2 assessments by role.
export default function AssessmentLibraryPage() {
  const { can } = useAuth()
  const { notify } = useToast()
  const navigate = useNavigate()
  const [role, setRole] = useState('')
  const { data, loading, error, reload } = useAsync(() => listAssessments({ role: role.trim() || undefined, page_size: 100 }), [role])
  const [adding, setAdding] = useState(false)
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState({})

  const create = async (body) => {
    setBusy(true)
    setErrors({})
    try {
      const a = await createAssessment(body)
      notify('Assessment created')
      navigate(`/app/assessments/${a.id}`)
    } catch (err) {
      setErrors(err.fields || {})
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const columns = [
    { key: 'title', label: 'Assessment', primary: true },
    { key: 'role', label: 'Role' },
    { key: 'task_count', label: 'Tasks' },
    { key: 'duration_min', label: 'Minutes' },
    { key: 'pass_percent', label: 'Pass mark', render: (a) => `${a.pass_percent}%` },
    { key: 'is_active', label: 'Status', render: (a) => <Badge tone={a.is_active ? 'green' : 'gray'}>{a.is_active ? 'Active' : 'Inactive'}</Badge> },
  ]
  return (
    <>
      <PageHeader title="Assessment library" subtitle="Round 2 coding, debugging, real-time and project tasks"
        actions={<>
          {can('interviews.read') && <Button variant="secondary" icon="bi-clipboard-data" onClick={() => navigate('/app/round2')}>Round 2 results</Button>}
          {can('aptitude.create') && <Button icon="bi-plus-lg" onClick={() => { setErrors({}); setAdding(true) }}>New assessment</Button>}
        </>} />
      <div className="mb-4 max-w-sm">
        <FormInput aria-label="Filter by role" placeholder="Role, e.g. backend-developer" value={role} onChange={(e) => setRole(e.target.value)} />
      </div>
      {loading && <Spinner label="Loading assessments" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-code-square" title="No assessments" />}
      {data && data.results.length > 0 && <DataTable columns={columns} rows={data.results} onRowClick={(a) => navigate(`/app/assessments/${a.id}`)} />}
      {adding && <AssessmentDialog busy={busy} errors={errors} onSave={create} onClose={() => setAdding(false)} />}
    </>
  )
}
