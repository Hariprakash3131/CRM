import { useState } from 'react'
import Button from '../ui/Button.jsx'
import FileUpload from '../ui/FileUpload.jsx'
import Modal from '../ui/Modal.jsx'
import { CSV_HELP } from '../../config/aptitude.js'

// CSV import: the API imports all rows or none and lists the bad rows.
export default function ImportDialog({ onImport, onClose }) {
  const [files, setFiles] = useState([])
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const run = async () => {
    setBusy(true)
    setError('')
    try {
      setResult(await onImport(files[0]))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal open title="Import questions from CSV" onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Close</Button><Button busy={busy} disabled={!files.length} onClick={run}>Import</Button></>}>
      <p className="mb-3 text-sm text-slate-600">{CSV_HELP}</p>
      <FileUpload label="CSV file" accept=".csv,text/csv" files={files} onChange={(f) => { setFiles(f); setResult(null) }} />
      {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
      {result && (
        <div role="status" className="mt-3 text-sm">
          {result.created > 0 && <p className="text-emerald-700">{result.created} questions imported.</p>}
          {result.errors?.length > 0 && (
            <>
              <p className="font-medium text-red-700">Nothing was imported. Fix these rows:</p>
              <ul className="mt-1 list-disc pl-5 text-red-700">
                {result.errors.map((e, i) => <li key={i}>Row {e.row ?? '?'}: {e.error || e.message || JSON.stringify(e)}</li>)}
              </ul>
            </>
          )}
        </div>
      )}
    </Modal>
  )
}
