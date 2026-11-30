import { useState } from 'react'
import { createRole } from '../../api/platform.js'
import Button from '../ui/Button.jsx'
import FormInput from '../ui/FormInput.jsx'
import Modal from '../ui/Modal.jsx'
import Select from '../ui/Select.jsx'

export default function NewRoleDialog({ onClose, onSaved }) {
  const [form, setForm] = useState({ name: '', description: '', user_type: 'staff' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const save = async () => {
    setBusy(true)
    try {
      onSaved(await createRole(form))
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      open
      title="New role"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy} onClick={save}>Create</Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        <FormInput label="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} error={error?.fields?.name} />
        <FormInput label="Description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
        <Select
          label="For"
          value={form.user_type}
          onChange={(e) => setForm({ ...form, user_type: e.target.value })}
          options={[
            { value: 'staff', label: 'Staff' },
            { value: 'client', label: 'Client' },
            { value: 'candidate', label: 'Candidate' },
          ]}
        />
        {error && !error.fields?.name && <p role="alert" className="text-sm text-red-600">{error.message}</p>}
      </div>
    </Modal>
  )
}
