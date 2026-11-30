import { useState } from 'react'
import Button from '../ui/Button.jsx'
import Modal from '../ui/Modal.jsx'
import TagInput from '../ui/TagInput.jsx'
import TextArea from '../ui/TextArea.jsx'

export default function TalentPoolDialog({ name, busy, onConfirm, onClose }) {
  const [tags, setTags] = useState([])
  const [note, setNote] = useState('')
  return (
    <Modal
      open
      title={`Add ${name} to the talent pool`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy} onClick={() => onConfirm(tags.map((t) => t.name), note.trim())}>Add to pool</Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        <TagInput label="Tags" value={tags} onChange={setTags} withRequired={false} />
        <TextArea label="Note (optional)" rows={3} value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
    </Modal>
  )
}
