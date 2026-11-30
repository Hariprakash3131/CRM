import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { bulkUpload, getBulkUpload, getJob } from '../../api/jobs.js'
import useAsync from '../../hooks/useAsync.js'
import useToast from '../../components/toast/useToast.js'
import Button from '../../components/ui/Button.jsx'
import DataTable from '../../components/ui/DataTable.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import FileUpload from '../../components/ui/FileUpload.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'

const MAX_FILES = 50
const MAX_BYTES = 5 * 1024 * 1024
export const POLL_MS = 2000

// CVs are parsed in the background (Celery); this page polls /bulk-uploads/{id} until done.
export default function BulkUploadPage() {
  const { id } = useParams()
  const { notify } = useToast()
  const job = useAsync(() => getJob(id), [id])
  const [files, setFiles] = useState([])
  const [notifyCandidates, setNotifyCandidates] = useState(true)
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState({})
  const [upload, setUpload] = useState(null)

  const running = upload && upload.status !== 'done'
  useEffect(() => {
    if (!running) return undefined
    const timer = setTimeout(async () => {
      try {
        setUpload(await getBulkUpload(upload.id))
      } catch (err) {
        notify(err.message, 'error')
      }
    }, POLL_MS)
    return () => clearTimeout(timer)
  }, [running, upload, notify])

  const start = async () => {
    setBusy(true)
    setErrors({})
    try {
      setUpload(await bulkUpload(id, files, notifyCandidates))
      setFiles([])
    } catch (err) {
      setErrors(err.fields || {})
      notify(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  if (job.loading) return <Spinner label="Loading job" />
  if (job.error) return <ErrorState error={job.error} onRetry={job.reload} />

  const columns = [
    { key: 'original_name', label: 'File', primary: true },
    { key: 'status', label: 'Result', render: (i) => <StatusBadge status={i.status} /> },
    { key: 'error', label: 'Note', render: (i) => i.error || '–' },
  ]

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <PageHeader
        title="Bulk CV upload"
        subtitle={<>For <Link to={`/app/jobs/${id}`} className="text-indigo-700 hover:underline">{job.data.title}</Link>. Duplicates are matched by email and phone.</>}
      />
      <section className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-4">
        <FileUpload
          label="CV files"
          accept=".pdf,.docx"
          multiple
          maxBytes={MAX_BYTES}
          files={files}
          onChange={(list) => setFiles(list.slice(0, MAX_FILES))}
          error={errors.files}
          hint={`PDF or Word, up to 5 MB each, ${MAX_FILES} files at a time`}
        />
        <label className="flex min-h-10 items-center gap-2 text-sm text-slate-700">
          <input type="checkbox" checked={notifyCandidates} onChange={(e) => setNotifyCandidates(e.target.checked)} />
          Email each new candidate a link to complete their profile
        </label>
        <div className="flex justify-end">
          <Button icon="bi-upload" busy={busy} disabled={!files.length || running} onClick={start}>
            Upload {files.length || ''} CV{files.length === 1 ? '' : 's'}
          </Button>
        </div>
      </section>
      {upload && (
        <section className="flex flex-col gap-3" aria-live="polite">
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <StatusBadge status={upload.status} />
            {running && <Spinner label="Processing CVs" />}
            <span>{upload.total} files · {upload.created_count} new · {upload.duplicate_count} duplicates · {upload.failed_count} failed</span>
          </div>
          {upload.items?.length > 0 && <DataTable columns={columns} rows={upload.items} />}
        </section>
      )}
    </div>
  )
}
