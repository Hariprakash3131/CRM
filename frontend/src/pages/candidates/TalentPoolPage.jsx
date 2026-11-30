import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listTalentPool, removeFromTalentPool } from '../../api/candidates.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Button from '../../components/ui/Button.jsx'
import ConfirmDialog from '../../components/ui/ConfirmDialog.jsx'
import DataTable from '../../components/ui/DataTable.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FormInput from '../../components/ui/FormInput.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Pagination from '../../components/ui/Pagination.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import { shortDate } from '../../config/candidates.js'

export default function TalentPoolPage() {
  const { can } = useAuth()
  const { notify } = useToast()
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const [tag, setTag] = useState('')
  const { data, loading, error, reload } = useAsync(() => listTalentPool({ page, tag: tag || undefined }), [page, tag])
  const [removing, setRemoving] = useState(null)
  const [busy, setBusy] = useState(false)

  const remove = async () => {
    setBusy(true)
    try {
      await removeFromTalentPool(removing.id)
      notify('Removed from talent pool')
      setRemoving(null)
      reload()
    } catch (err) {
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const columns = [
    { key: 'candidate_name', label: 'Candidate', primary: true },
    {
      key: 'tags',
      label: 'Tags',
      render: (e) => (
        <span className="inline-flex flex-wrap justify-end gap-1 sm:justify-start">
          {(e.tags || []).map((t) => <span key={t} className="rounded-full bg-slate-100 px-2 py-0.5 text-xs">{t}</span>)}
          {!e.tags?.length && '–'}
        </span>
      ),
    },
    { key: 'note', label: 'Note', render: (e) => e.note || '–' },
    { key: 'created_at', label: 'Added', render: (e) => shortDate(e.created_at) },
  ]

  return (
    <>
      <PageHeader title="Talent pool" subtitle="Good candidates kept for future openings" />
      <div className="mb-4 max-w-sm">
        <FormInput aria-label="Filter by tag" placeholder="Filter by tag" value={tag} onChange={(e) => { setPage(1); setTag(e.target.value) }} />
      </div>
      {loading && <Spinner label="Loading talent pool" />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && (
        <EmptyState icon="bi-collection" title="The talent pool is empty" text="Add candidates from their profile page." />
      )}
      {data && data.results.length > 0 && (
        <DataTable
          columns={columns}
          rows={data.results}
          onRowClick={(e) => navigate(`/app/candidates/${e.candidate}`)}
          actions={can('candidates.delete') ? (e) => <Button variant="ghost" onClick={() => setRemoving(e)}>Remove</Button> : undefined}
        />
      )}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}
      <ConfirmDialog
        open={Boolean(removing)}
        title="Remove from talent pool?"
        text={`${removing?.candidate_name} stays in the candidate database.`}
        confirmLabel="Remove"
        danger
        busy={busy}
        onConfirm={remove}
        onClose={() => setRemoving(null)}
      />
    </>
  )
}
