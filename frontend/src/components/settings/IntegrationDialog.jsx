import { useState } from 'react'
import { createIntegration, updateIntegration } from '../../api/platform.js'
import Button from '../ui/Button.jsx'
import FormInput from '../ui/FormInput.jsx'
import Modal from '../ui/Modal.jsx'

// Key / value rows for an integration's config. Existing secrets are not shown; type a value
// to replace one (blank rows are ignored).
export default function IntegrationDialog({ kind, label, integ, onClose, onSaved }) {
  const [rows, setRows] = useState(() =>
    (integ?.configured_keys?.length ? integ.configured_keys : ['']).map((key) => ({ key, value: '' })),
  )
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const setRow = (i, field, val) => setRows((r) => r.map((row, j) => (j === i ? { ...row, [field]: val } : row)))
  const save = async () => {
    const config = Object.fromEntries(rows.filter((r) => r.key.trim() && r.value).map((r) => [r.key.trim(), r.value]))
    setBusy(true)
    setError(null)
    try {
      if (integ) await updateIntegration(integ.id, { config })
      else await createIntegration({ kind, config, is_enabled: false })
      onSaved()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      open
      title={label}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy} onClick={save}>Save</Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        {rows.map((row, i) => (
          <div key={i} className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <FormInput label={i === 0 ? 'Setting' : undefined} aria-label="Setting" value={row.key} onChange={(e) => setRow(i, 'key', e.target.value)} placeholder="e.g. host" />
            <FormInput
              label={i === 0 ? 'Value' : undefined}
              aria-label="Value"
              type="password"
              autoComplete="off"
              value={row.value}
              onChange={(e) => setRow(i, 'value', e.target.value)}
              placeholder={integ ? 'unchanged' : ''}
            />
          </div>
        ))}
        <button type="button" onClick={() => setRows((r) => [...r, { key: '', value: '' }])} className="self-start text-sm text-indigo-600 hover:underline">
          + Add a setting
        </button>
        {error && <p role="alert" className="text-sm text-red-600">{error.message}</p>}
      </div>
    </Modal>
  )
}
