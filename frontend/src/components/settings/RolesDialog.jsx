import { useState } from 'react'
import { setUserRoles } from '../../api/platform.js'
import Button from '../ui/Button.jsx'
import Modal from '../ui/Modal.jsx'

export default function RolesDialog({ user, roles, onClose, onSaved }) {
  const [selected, setSelected] = useState(() => new Set(roles.filter((r) => user.roles?.includes(r.name)).map((r) => r.id)))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const flip = (id) =>
    setSelected((s) => {
      const next = new Set(s)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  const save = async () => {
    setBusy(true)
    try {
      await setUserRoles(user.id, [...selected])
      onSaved()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      open
      title={`Roles of ${user.full_name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy} onClick={save}>Save roles</Button>
        </>
      }
    >
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-sm text-slate-600">Changes apply at once.</legend>
        {roles.map((r) => (
          <label key={r.id} className="flex min-h-10 items-center gap-3 rounded-md border border-slate-200 px-3 py-2 text-sm">
            <input type="checkbox" checked={selected.has(r.id)} onChange={() => flip(r.id)} />
            <span>
              <span className="font-medium">{r.name}</span>
              {r.description && <span className="block text-xs text-slate-500">{r.description}</span>}
            </span>
          </label>
        ))}
      </fieldset>
      {error && <p role="alert" className="mt-3 text-sm text-red-600">{error}</p>}
    </Modal>
  )
}
