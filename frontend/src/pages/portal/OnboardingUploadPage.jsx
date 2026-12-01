import { useState } from 'react'
import { uploadBlob } from '../../api/aptitude.js'
import { confirmDocument, documentUploadUrl, myDocuments } from '../../api/hiring.js'
import useAsync from '../../hooks/useAsync.js'
import EmptyState from '../../components/ui/EmptyState.jsx'
import ErrorState from '../../components/ui/ErrorState.jsx'
import PageHeader from '../../components/ui/PageHeader.jsx'
import Spinner from '../../components/ui/Spinner.jsx'
import StatusBadge from '../../components/ui/StatusBadge.jsx'
import { docType } from '../../config/hiring.js'

const MAX = 10 * 1024 * 1024

// /portal/onboarding — upload each joining document (PDF / JPG / PNG); re-upload if rejected.
export default function OnboardingUploadPage() {
  const { data, loading, error, reload } = useAsync(() => myDocuments(), [])
  const [busy, setBusy] = useState(null)
  const [message, setMessage] = useState({})

  const upload = async (doc, file) => {
    setMessage((m) => ({ ...m, [doc.id]: '' }))
    const type = docType(file)
    if (!type) return setMessage((m) => ({ ...m, [doc.id]: 'Use a PDF, JPG or PNG file.' }))
    if (file.size > MAX) return setMessage((m) => ({ ...m, [doc.id]: 'The file must be 10 MB or smaller.' }))
    setBusy(doc.id)
    try {
      const path = await uploadBlob(await documentUploadUrl(doc.id, type), file)
      await confirmDocument(doc.id, path, file.name)
      reload()
    } catch (err) {
      setMessage((m) => ({ ...m, [doc.id]: err.message }))
    } finally {
      setBusy(null)
    }
    return null
  }

  if (loading) return <Spinner label="Loading your checklist" />
  if (error) return <ErrorState error={error} onRetry={reload} />
  const done = data.filter((d) => d.status === 'verified').length
  return (
    <>
      <PageHeader title="Joining documents" subtitle={data.length ? `${done} of ${data.length} verified` : undefined} />
      {data.length === 0 && <EmptyState icon="bi-folder2" title="Nothing to upload yet" text="Your checklist appears after you accept an offer." />}
      <ul className="flex flex-col gap-3">
        {data.map((d) => (
          <li key={d.id} className="flex flex-col gap-2 rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-medium text-slate-900">{d.label}</span>
              <StatusBadge status={d.status} />
            </div>
            {d.original_name && <p className="text-xs text-slate-500">{d.original_name}</p>}
            {d.status === 'rejected' && <p className="text-sm text-red-700">Please upload again: {d.reject_reason}</p>}
            {d.status !== 'verified' && (
              <label className={`inline-flex min-h-11 cursor-pointer items-center gap-2 self-start rounded-md border border-slate-300 px-4 text-sm font-medium ${busy === d.id ? 'opacity-60' : ''}`}>
                <i className="bi bi-upload" aria-hidden="true" />
                {busy === d.id ? 'Uploading…' : d.original_name ? 'Replace file' : 'Upload file'}
                <input type="file" className="sr-only" accept=".pdf,.jpg,.jpeg,.png" disabled={busy !== null} aria-label={`Upload ${d.label}`}
                  onChange={(e) => e.target.files[0] && upload(d, e.target.files[0])} />
              </label>
            )}
            {message[d.id] && <p role="alert" className="text-sm text-red-700">{message[d.id]}</p>}
          </li>
        ))}
      </ul>
    </>
  )
}
