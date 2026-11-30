import { useState } from 'react'
import Button from '../ui/Button.jsx'
import FormInput from '../ui/FormInput.jsx'
import Modal from '../ui/Modal.jsx'
import TextArea from '../ui/TextArea.jsx'

export default function AssessmentDialog({ assessment, busy, errors = {}, onSave, onClose }) {
  const [f, setF] = useState(assessment || { role: '', title: '', description: '', duration_min: 60, pass_percent: 60, is_active: true })
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))
  return (
    <Modal open title={assessment ? 'Edit assessment' : 'New assessment'} onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button busy={busy} disabled={!f.title.trim() || !f.role.trim()}
          onClick={() => onSave({ role: f.role.trim(), title: f.title.trim(), description: f.description, duration_min: Number(f.duration_min), pass_percent: Number(f.pass_percent), is_active: f.is_active })}>Save</Button></>}>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <FormInput label="Role" placeholder="backend-developer" value={f.role} onChange={set('role')} error={errors.role} />
        <FormInput label="Title" value={f.title} onChange={set('title')} error={errors.title} />
        <TextArea label="Description" rows={3} className="sm:col-span-2" value={f.description} onChange={set('description')} />
        <FormInput label="Duration (minutes)" type="number" min="10" value={f.duration_min} onChange={set('duration_min')} error={errors.duration_min} />
        <FormInput label="Pass mark (%)" type="number" min="0" max="100" value={f.pass_percent} onChange={set('pass_percent')} error={errors.pass_percent} />
        <label className="flex min-h-10 items-center gap-2 text-sm"><input type="checkbox" checked={f.is_active} onChange={set('is_active')} />Active</label>
      </div>
    </Modal>
  )
}
