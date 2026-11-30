import { useState } from 'react'
import { createQuestion, deleteQuestion, importQuestions, listQuestions, updateQuestion } from '../../api/aptitude.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import ImportDialog from '../../components/aptitude/ImportDialog.jsx'
import QuestionDialog from '../../components/aptitude/QuestionDialog.jsx'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import ConfirmDialog from '../../components/ui/ConfirmDialog.jsx'
import DataTable from '../../components/ui/DataTable.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Pagination from '../../components/ui/Pagination.jsx'
import Select from '../../components/ui/Select.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { DIFFICULTIES, QUESTION_KINDS } from '../../config/aptitude.js'

const DIFF_TONE = { easy: 'green', medium: 'amber', hard: 'red' }

export default function QuestionBankPage() {
  const { can } = useAuth()
  const { notify } = useToast()
  const [page, setPage] = useState(1)
  const [filters, setFilters] = useState({ search: '', difficulty: '', topic: '' })
  const { data, loading, error, reload } = useAsync(
    () => listQuestions({ page, search: filters.search || undefined, difficulty: filters.difficulty || undefined, topic: filters.topic || undefined }),
    [page, filters],
  )
  const [editing, setEditing] = useState(null) // question or 'new'
  const [deleting, setDeleting] = useState(null)
  const [importing, setImporting] = useState(false)
  const [busy, setBusy] = useState(false)
  const [fieldErrors, setFieldErrors] = useState({})
  const setFilter = (k) => (e) => { setPage(1); setFilters((f) => ({ ...f, [k]: e.target.value })) }

  const save = async (body) => {
    setBusy(true)
    setFieldErrors({})
    try {
      if (editing === 'new') await createQuestion(body)
      else await updateQuestion(editing.id, body)
      notify('Question saved')
      setEditing(null)
      reload()
    } catch (err) {
      setFieldErrors(err.fields || {})
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }
  const remove = async () => {
    setBusy(true)
    try {
      await deleteQuestion(deleting.id)
      notify('Question deleted')
      setDeleting(null)
      reload()
    } catch (err) {
      notify(err.message, 'error')
      setDeleting(null)
    } finally {
      setBusy(false)
    }
  }

  const columns = [
    { key: 'text', label: 'Question', primary: true, render: (q) => <span className="line-clamp-2">{q.text}</span> },
    { key: 'topic', label: 'Topic' },
    { key: 'difficulty', label: 'Difficulty', render: (q) => <Badge tone={DIFF_TONE[q.difficulty]}>{q.difficulty}</Badge> },
    { key: 'kind', label: 'Type', render: (q) => QUESTION_KINDS.find((k) => k.value === q.kind)?.label.split(' (')[0] },
    { key: 'marks', label: 'Marks' },
    { key: 'is_active', label: 'Active', render: (q) => (q.is_active ? 'Yes' : 'No') },
  ]

  return (
    <>
      <PageHeader
        title="Question bank"
        subtitle="Each candidate gets a random paper from these, by difficulty"
        actions={
          can('aptitude.create') && (
            <>
              <Button variant="secondary" icon="bi-filetype-csv" onClick={() => setImporting(true)}>Import CSV</Button>
              <Button icon="bi-plus-lg" onClick={() => { setFieldErrors({}); setEditing('new') }}>New question</Button>
            </>
          )
        }
      />
      <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <FormInput aria-label="Search questions" placeholder="Search text or topic" value={filters.search} onChange={setFilter('search')} />
        <FormInput aria-label="Topic" placeholder="Topic" value={filters.topic} onChange={setFilter('topic')} />
        <Select aria-label="Difficulty" options={[{ value: '', label: 'Any difficulty' }, ...DIFFICULTIES]} value={filters.difficulty} onChange={setFilter('difficulty')} />
      </div>
      {loading && <Spinner label="Loading questions" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState icon="bi-patch-question" title="No questions found" text="Add questions or import a CSV." />}
      {data && data.results.length > 0 && (
        <DataTable
          columns={columns}
          rows={data.results}
          onRowClick={can('aptitude.update') ? (q) => { setFieldErrors({}); setEditing(q) } : undefined}
          actions={can('aptitude.delete') ? (q) => <Button variant="ghost" icon="bi-trash" aria-label={`Delete question ${q.id}`} onClick={() => setDeleting(q)} /> : undefined}
        />
      )}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}

      {editing && <QuestionDialog question={editing === 'new' ? null : editing} busy={busy} errors={fieldErrors} onSave={save} onClose={() => setEditing(null)} />}
      {importing && <ImportDialog onImport={async (file) => { const r = await importQuestions(file); if (r.created) reload(); return r }} onClose={() => setImporting(false)} />}
      <ConfirmDialog open={Boolean(deleting)} title="Delete this question?" danger busy={busy}
        text="Questions already used in a test cannot be deleted; mark them inactive instead." confirmLabel="Delete"
        onConfirm={remove} onClose={() => setDeleting(null)} />
    </>
  )
}
