import { useState } from 'react'
import { previewTemplate, updateTemplate } from '../../api/platform.js'
import useToast from '../toast/useToast.js'
import Button from '../ui/Button.jsx'
import FormInput from '../ui/FormInput.jsx'
import Modal from '../ui/Modal.jsx'
import TextArea from '../ui/TextArea.jsx'

export default function TemplateDialog({ template, editable, onClose, onSaved }) {
  const { notify } = useToast()
  const [form, setForm] = useState({
    subject: template.subject,
    body: template.body,
    is_active: template.is_active,
    provider_template_id: template.provider_template_id || '',
  })
  const [preview, setPreview] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      await updateTemplate(template.id, form)
      notify('Template saved')
      onSaved()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  const showPreview = async () => {
    try {
      setPreview(await previewTemplate(template.id, { name: 'Asha (example)', company: 'Your company' }))
    } catch (err) {
      setError(err)
    }
  }

  return (
    <Modal
      open
      title={`${template.code} · ${template.channel} · ${template.language}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={showPreview}>Preview</Button>
          {editable && <Button busy={busy} onClick={save}>Save</Button>}
        </>
      }
    >
      <div className="flex flex-col gap-3">
        {template.channel === 'email' && (
          <FormInput label="Subject" disabled={!editable} value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} error={error?.fields?.subject} />
        )}
        <TextArea label="Message" rows={8} disabled={!editable} value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} error={error?.fields?.body} />
        <p className="text-xs text-slate-500">Use placeholders like {'{{ name }}'}, {'{{ company }}'}, {'{{ job_title }}'}.</p>
        {template.channel !== 'email' && (
          <FormInput
            label="Approved template id (MSG91 / WhatsApp)"
            disabled={!editable}
            value={form.provider_template_id}
            onChange={(e) => setForm({ ...form, provider_template_id: e.target.value })}
          />
        )}
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" disabled={!editable} checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
          Active
        </label>
        {error && !error.fields?.body && !error.fields?.subject && <p role="alert" className="text-sm text-red-600">{error.message}</p>}
        {preview && (
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-sm">
            {preview.subject && <p className="mb-2 font-medium">{preview.subject}</p>}
            <p className="whitespace-pre-wrap text-slate-700">{preview.body}</p>
          </div>
        )}
      </div>
    </Modal>
  )
}
