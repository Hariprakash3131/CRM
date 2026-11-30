import { useState } from 'react'
import { createUser, listTeams } from '../../api/platform.js'
import useAsync from '../../hooks/useAsync.js'
import Button from '../ui/Button.jsx'
import FormInput from '../ui/FormInput.jsx'
import Modal from '../ui/Modal.jsx'
import Select from '../ui/Select.jsx'

export default function AddUserDialog({ roles, onClose, onSaved }) {
  const teams = useAsync(() => listTeams(), [])
  const [form, setForm] = useState({ full_name: '', email: '', phone: '', password: '', team: '', role: roles[0]?.id || '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      await createUser({
        full_name: form.full_name,
        email: form.email,
        phone: form.phone,
        password: form.password,
        user_type: 'staff',
        team: form.team || null,
        role_ids: form.role ? [Number(form.role)] : [],
      })
      onSaved()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  const f = error?.fields || {}
  return (
    <Modal
      open
      title="Add staff user"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy} onClick={save}>Create user</Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        <FormInput label="Full name" value={form.full_name} onChange={set('full_name')} error={f.full_name} />
        <FormInput label="Email" type="email" value={form.email} onChange={set('email')} error={f.email} />
        <FormInput label="Mobile" value={form.phone} onChange={set('phone')} error={f.phone} hint="+91 added for 10-digit numbers" />
        <FormInput label="Temporary password" type="password" value={form.password} onChange={set('password')} error={f.password} />
        <Select
          label="Team"
          value={form.team}
          onChange={set('team')}
          options={[{ value: '', label: 'No team' }, ...(teams.data?.results || []).map((t) => ({ value: t.id, label: t.name }))]}
        />
        <Select label="Role" value={form.role} onChange={set('role')} options={roles.map((r) => ({ value: r.id, label: r.name }))} />
        {error && !Object.keys(f).length && <p role="alert" className="text-sm text-red-600">{error.message}</p>}
      </div>
    </Modal>
  )
}
