import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { createTask, deleteTask, getAssessment, listLanguages, listTasks, updateAssessment, updateTask } from '../../api/round2.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import AssessmentDialog from '../../components/round2/AssessmentDialog.jsx'
import TaskDialog from '../../components/round2/TaskDialog.jsx'
import Button from '../../components/ui/Button.jsx'
import ConfirmDialog from '../../components/ui/ConfirmDialog.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { CODE_KINDS, LANGUAGE_NAMES, kindLabel } from '../../config/round2.js'

// /app/assessments/:id — one assessment and its tasks (hidden test cases stay on the staff side).
export default function AssessmentDetailPage() {
  const { id } = useParams()
  const { can } = useAuth()
  const { notify } = useToast()
  const assessment = useAsync(() => getAssessment(id), [id])
  const tasks = useAsync(() => listTasks(id), [id])
  const languages = useAsync(() => listLanguages(), [])
  const [editing, setEditing] = useState(null) // task | 'new' | 'assessment'
  const [deleting, setDeleting] = useState(null)
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState({})

  const run = async (fn, ok, after) => {
    setBusy(true)
    setErrors({})
    try {
      await fn()
      notify(ok)
      setEditing(null)
      after()
    } catch (err) {
      setErrors(err.fields || {})
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  if (assessment.loading) return <Spinner label="Loading assessment" />
  if (assessment.error) return <ErrorState error={assessment.error} onRetry={assessment.reload} />
  const a = assessment.data
  const list = tasks.data?.results || []
  const langName = (lid) => languages.data?.find((l) => l.id === lid)?.name || `${LANGUAGE_NAMES[lid] || `#${lid}`} (not available on this runner)`

  return (
    <div className="flex flex-col gap-4">
      <PageHeader title={a.title} subtitle={`${a.role} · ${a.duration_min} minutes · pass mark ${a.pass_percent}%${a.is_active ? '' : ' · inactive'}`}
        actions={<>
          {can('aptitude.update') && <Button variant="secondary" icon="bi-pencil" onClick={() => { setErrors({}); setEditing('assessment') }}>Edit</Button>}
          {can('aptitude.create') && <Button icon="bi-plus-lg" onClick={() => { setErrors({}); setEditing('new') }}>Add task</Button>}
        </>} />
      {a.description && <p className="text-sm text-slate-700">{a.description}</p>}
      {tasks.loading && <Spinner label="Loading tasks" />}
      {tasks.error && <ErrorState error={tasks.error} onRetry={tasks.reload} />}
      {tasks.data && list.length === 0 && <EmptyState icon="bi-list-task" title="No tasks yet" text="Candidates cannot be assigned an empty assessment." />}
      <ul className="flex flex-col gap-3">
        {list.map((t) => (
          <li key={t.id} className="flex flex-col gap-2 rounded-lg border border-slate-200 bg-white p-4 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0">
              <p className="font-medium text-slate-900">{t.order}. {t.title}</p>
              <p className="text-xs text-slate-500">{kindLabel(t.kind)} · {t.max_score} points · weight {t.weight}</p>
              <p className="mt-1 line-clamp-2 text-sm text-slate-600">{t.statement}</p>
              <p className="mt-1 text-xs text-slate-500">
                {CODE_KINDS.includes(t.kind)
                  ? `${t.test_cases.length} test cases (${t.test_cases.filter((c) => c.is_hidden).length} hidden) · ${t.allowed_languages.length ? t.allowed_languages.map(langName).join(', ') : 'all languages'}`
                  : `Rubric: ${t.rubric.join('; ')}`}
              </p>
            </div>
            <div className="flex shrink-0 gap-2">
              {can('aptitude.update') && <Button variant="secondary" onClick={() => { setErrors({}); setEditing(t) }}>Edit</Button>}
              {can('aptitude.delete') && <Button variant="ghost" icon="bi-trash" aria-label={`Delete ${t.title}`} onClick={() => setDeleting(t)} />}
            </div>
          </li>
        ))}
      </ul>

      {editing === 'assessment' && (
        <AssessmentDialog assessment={a} busy={busy} errors={errors} onClose={() => setEditing(null)}
          onSave={(body) => run(() => updateAssessment(id, body), 'Assessment saved', assessment.reload)} />
      )}
      {editing && editing !== 'assessment' && (
        <TaskDialog assessmentId={Number(id)} task={editing === 'new' ? null : editing} nextOrder={list.length + 1}
          languages={languages.data || []} busy={busy} errors={errors} onClose={() => setEditing(null)}
          onSave={(body) => run(() => (editing === 'new' ? createTask(body) : updateTask(editing.id, body)), 'Task saved', () => { tasks.reload(); assessment.reload() })} />
      )}
      <ConfirmDialog open={Boolean(deleting)} title="Delete this task?" danger busy={busy} confirmLabel="Delete"
        text="Tasks that candidates already answered cannot be deleted."
        onConfirm={() => run(() => deleteTask(deleting.id), 'Task deleted', () => { setDeleting(null); tasks.reload(); assessment.reload() }).finally(() => setDeleting(null))}
        onClose={() => setDeleting(null)} />
    </div>
  )
}
