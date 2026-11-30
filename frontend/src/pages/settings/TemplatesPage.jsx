import { useState } from 'react'
import { listMessageLogs, listTemplates } from '../../api/platform.js'
import useAuth from '../../auth/useAuth.js'
import useAsync from '../../hooks/useAsync.js'
import Badge from '../../components/ui/Badge.jsx'
import Button from '../../components/ui/Button.jsx'
import DataTable from '../../components/ui/DataTable.jsx'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Pagination from '../../components/ui/Pagination.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import TemplateDialog from '../../components/settings/TemplateDialog.jsx'

const STATUS_TONE = { sent: 'green', delivered: 'green', queued: 'amber', failed: 'red' }

export default function TemplatesPage() {
  const { can } = useAuth()
  const [tab, setTab] = useState('templates')
  const [page, setPage] = useState(1)
  const [editing, setEditing] = useState(null)
  const load = () => (tab === 'templates' ? listTemplates({ page }) : listMessageLogs({ page }))
  const { data, loading, error, reload } = useAsync(load, [tab, page])

  const templateCols = [
    { key: 'code', label: 'Template', primary: true },
    { key: 'channel', label: 'Channel', render: (t) => <Badge tone="blue">{t.channel}</Badge> },
    { key: 'language', label: 'Language' },
    { key: 'subject', label: 'Subject', render: (t) => t.subject || '–' },
    { key: 'is_active', label: 'Active', render: (t) => (t.is_active ? 'Yes' : 'No') },
  ]
  const logCols = [
    { key: 'template_code', label: 'Template', primary: true, render: (m) => m.template_code || '–' },
    { key: 'channel', label: 'Channel' },
    { key: 'to_masked', label: 'To' },
    { key: 'status', label: 'Status', render: (m) => <Badge tone={STATUS_TONE[m.status] || 'gray'}>{m.status}</Badge> },
    { key: 'created_at', label: 'When', render: (m) => new Date(m.created_at).toLocaleString() },
  ]

  const tabBtn = (key, label) => (
    <button
      type="button"
      role="tab"
      aria-selected={tab === key}
      onClick={() => {
        setTab(key)
        setPage(1)
      }}
      className={`min-h-10 border-b-2 px-3 text-sm ${tab === key ? 'border-indigo-600 font-medium text-indigo-700' : 'border-transparent text-slate-500'}`}
    >
      {label}
    </button>
  )

  return (
    <>
      <PageHeader title="Messages" subtitle="Email, SMS and WhatsApp templates and what was sent" />
      <div role="tablist" className="mb-4 flex gap-2 border-b border-slate-200">
        {tabBtn('templates', 'Templates')}
        {tabBtn('logs', 'Sent messages')}
      </div>
      {loading && <Spinner />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState title={tab === 'templates' ? 'No templates' : 'Nothing sent yet'} />}
      {data && data.results.length > 0 && (
        <DataTable
          columns={tab === 'templates' ? templateCols : logCols}
          rows={data.results}
          actions={
            tab === 'templates'
              ? (t) => (
                  <Button variant="secondary" onClick={() => setEditing(t)}>
                    {can('messages.update') ? 'Edit' : 'View'}
                  </Button>
                )
              : undefined
          }
        />
      )}
      {data && <Pagination page={page} count={data.count} onPage={setPage} />}
      {editing && (
        <TemplateDialog
          template={editing}
          editable={can('messages.update')}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            reload()
          }}
        />
      )}
    </>
  )
}
