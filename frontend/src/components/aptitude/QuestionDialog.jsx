import { useState } from 'react'
import Button from '../ui/Button.jsx'
import FormInput from '../ui/FormInput.jsx'
import Modal from '../ui/Modal.jsx'
import Select from '../ui/Select.jsx'
import TextArea from '../ui/TextArea.jsx'
import { DIFFICULTIES, QUESTION_KINDS, letter } from '../../config/aptitude.js'

const blank = { topic: '', difficulty: 'easy', kind: 'mcq_single', text: '', options: ['', ''], answer: [0], marks: 1, explanation: '', is_active: true }

const fromQuestion = (q) => ({
  ...q,
  options: q.kind === 'numeric' ? ['', ''] : q.options,
  answer: q.answer,
  numValue: q.kind === 'numeric' ? String(q.answer?.value ?? q.answer ?? '') : '',
  numTol: q.kind === 'numeric' ? String(q.answer?.tolerance ?? 0) : '0',
})

// Add or edit a question. onSave(body) returns a promise; API field errors come back via `errors`.
export default function QuestionDialog({ question, busy, errors = {}, onSave, onClose }) {
  const [f, setF] = useState(question ? fromQuestion(question) : { ...blank, numValue: '', numTol: '0' })
  const set = (patch) => setF((x) => ({ ...x, ...patch }))
  const numeric = f.kind === 'numeric'
  const multi = f.kind === 'mcq_multi'
  const answerList = Array.isArray(f.answer) ? f.answer : []

  const toggleCorrect = (i) => {
    if (!multi) return set({ answer: [i] })
    const s = new Set(answerList)
    if (s.has(i)) s.delete(i)
    else s.add(i)
    return set({ answer: [...s].sort((a, b) => a - b) })
  }
  const removeOption = (i) =>
    set({ options: f.options.filter((_, j) => j !== i), answer: answerList.filter((a) => a !== i).map((a) => (a > i ? a - 1 : a)) })

  const body = () => ({
    topic: f.topic.trim(), difficulty: f.difficulty, kind: f.kind, text: f.text.trim(),
    options: numeric ? [] : f.options.map((o) => o.trim()),
    answer: numeric ? { value: Number(f.numValue), tolerance: Number(f.numTol || 0) } : answerList,
    marks: Number(f.marks), explanation: f.explanation, is_active: f.is_active,
  })
  const err = (k) => [].concat(errors[k] || []).map((e) => (typeof e === 'string' ? e : JSON.stringify(e))).join(' ')

  return (
    <Modal open title={question ? 'Edit question' : 'New question'} onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button busy={busy} disabled={!f.text.trim() || !f.topic.trim()} onClick={() => onSave(body())}>Save</Button></>}>
      <div className="flex flex-col gap-3">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <FormInput label="Topic" placeholder="quantitative" value={f.topic} onChange={(e) => set({ topic: e.target.value })} error={err('topic')} />
          <Select label="Difficulty" options={DIFFICULTIES} value={f.difficulty} onChange={(e) => set({ difficulty: e.target.value })} />
        </div>
        <Select label="Type" options={QUESTION_KINDS} value={f.kind}
          onChange={(e) => set({ kind: e.target.value, answer: e.target.value === 'numeric' ? null : [0] })} />
        <TextArea label="Question" rows={3} value={f.text} onChange={(e) => set({ text: e.target.value })} error={err('text')} />
        {numeric ? (
          <div className="grid grid-cols-2 gap-3">
            <FormInput label="Correct answer" type="number" value={f.numValue} onChange={(e) => set({ numValue: e.target.value })} error={err('answer')} />
            <FormInput label="Tolerance (±)" type="number" min="0" step="any" value={f.numTol} onChange={(e) => set({ numTol: e.target.value })} />
          </div>
        ) : (
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium text-slate-700">Options (tick the correct {multi ? 'ones' : 'one'})</legend>
            {f.options.map((o, i) => (
              <div key={i} className="flex items-center gap-2">
                <input type={multi ? 'checkbox' : 'radio'} name="correct" aria-label={`Option ${letter(i)} is correct`}
                  checked={answerList.includes(i)} onChange={() => toggleCorrect(i)} className="h-5 w-5" />
                <span className="w-4 text-sm text-slate-500">{letter(i)}</span>
                <input aria-label={`Option ${letter(i)}`} value={o} onChange={(e) => set({ options: f.options.map((x, j) => (j === i ? e.target.value : x)) })}
                  className="min-h-10 min-w-0 flex-1 rounded-md border border-slate-300 px-3 text-sm" />
                {f.options.length > 2 && (
                  <button type="button" aria-label={`Remove option ${letter(i)}`} onClick={() => removeOption(i)} className="min-h-10 px-2 text-slate-500"><i className="bi bi-trash" aria-hidden="true" /></button>
                )}
              </div>
            ))}
            {f.options.length < 6 && <Button variant="ghost" icon="bi-plus" className="self-start" onClick={() => set({ options: [...f.options, ''] })}>Add option</Button>}
            {(err('options') || err('answer')) && <p className="text-xs text-red-600">{err('options')} {err('answer')}</p>}
          </fieldset>
        )}
        <div className="grid grid-cols-2 gap-3">
          <FormInput label="Marks" type="number" min="0" step="0.5" value={f.marks} onChange={(e) => set({ marks: e.target.value })} error={err('marks')} />
          <label className="flex min-h-10 items-center gap-2 self-end text-sm"><input type="checkbox" checked={f.is_active} onChange={(e) => set({ is_active: e.target.checked })} />Active</label>
        </div>
        <TextArea label="Explanation (optional)" rows={2} value={f.explanation} onChange={(e) => set({ explanation: e.target.value })} />
      </div>
    </Modal>
  )
}
