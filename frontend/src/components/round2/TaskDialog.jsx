import { useState } from 'react'
import Button from '../ui/Button.jsx'
import FormInput from '../ui/FormInput.jsx'
import Modal from '../ui/Modal.jsx'
import Select from '../ui/Select.jsx'
import TagInput from '../ui/TagInput.jsx'
import TextArea from '../ui/TextArea.jsx'
import { CODE_KINDS, TASK_KINDS } from '../../config/round2.js'

const blank = (assessment, order) => ({
  assessment, kind: 'coding', title: '', statement: '', starter_code: {}, allowed_languages: [], order, weight: 1,
  max_score: 10, time_limit_s: 2, memory_limit_kb: 128000, rubric: [], test_cases: [{ input: '', expected_output: '', is_hidden: false, weight: 1, order: 1 }],
})
const errText = (e) => [].concat(e || []).map((x) => (typeof x === 'string' ? x : JSON.stringify(x))).join(' ')

// Add or edit a Round 2 task. Code tasks need test cases (at least one hidden); written and
// project tasks need a rubric (what a good answer covers).
export default function TaskDialog({ assessmentId, task, nextOrder, languages, busy, errors = {}, onSave, onClose }) {
  const [f, setF] = useState(() => (task
    ? { ...task, starter_code: typeof task.starter_code === 'object' && task.starter_code ? task.starter_code : {}, rubric: task.rubric || [], test_cases: task.test_cases || [] }
    : blank(assessmentId, nextOrder)))
  const [rubric, setRubric] = useState(() => (f.rubric || []).map((name) => ({ name, required: true })))
  const set = (patch) => setF((x) => ({ ...x, ...patch }))
  const isCode = CODE_KINDS.includes(f.kind)
  // starter code boxes: the ticked languages, or all of them when none is ticked
  const starterLangs = f.allowed_languages.length ? languages.filter((l) => f.allowed_languages.includes(l.id)) : languages
  const setCase = (i, patch) => set({ test_cases: f.test_cases.map((c, j) => (j === i ? { ...c, ...patch } : c)) })

  const body = () => ({
    assessment: assessmentId, kind: f.kind, title: f.title.trim(), statement: f.statement,
    // one starter per language, only for the languages offered; empty ones are dropped
    starter_code: isCode ? Object.fromEntries(starterLangs.map((l) => [String(l.id), f.starter_code[String(l.id)] || '']).filter(([, v]) => v.trim())) : {},
    allowed_languages: isCode ? f.allowed_languages : [], order: Number(f.order), weight: Number(f.weight), max_score: Number(f.max_score),
    time_limit_s: Number(f.time_limit_s), memory_limit_kb: Number(f.memory_limit_kb),
    rubric: isCode ? [] : rubric.map((r) => r.name),
    ...(isCode ? { test_cases: f.test_cases.map((c, i) => ({ input: c.input, expected_output: c.expected_output, is_hidden: c.is_hidden, weight: Number(c.weight) || 1, order: i + 1 })) } : {}),
  })

  return (
    <Modal open title={task ? 'Edit task' : 'New task'} onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button busy={busy} disabled={!f.title.trim()} onClick={() => onSave(body())}>Save task</Button></>}>
      <div className="flex flex-col gap-3">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Select label="Type" options={TASK_KINDS} value={f.kind} onChange={(e) => set({ kind: e.target.value })} />
          <FormInput label="Title" value={f.title} onChange={(e) => set({ title: e.target.value })} error={errText(errors.title)} />
        </div>
        <TextArea label="Task statement" rows={5} value={f.statement} onChange={(e) => set({ statement: e.target.value })} error={errText(errors.statement)} />
        {isCode && (
          <>
            <fieldset>
              <legend className="mb-1 text-sm font-medium text-slate-700">Languages (none ticked = all)</legend>
              <div className="flex flex-wrap gap-2">
                {languages.map((l) => (
                  <label key={l.id} className="flex min-h-10 items-center gap-2 rounded-md border border-slate-300 px-2 text-sm">
                    <input type="checkbox" checked={f.allowed_languages.includes(l.id)}
                      onChange={() => set({ allowed_languages: f.allowed_languages.includes(l.id) ? f.allowed_languages.filter((x) => x !== l.id) : [...f.allowed_languages, l.id] })} />
                    {l.name}
                  </label>
                ))}
              </div>
              {errors.allowed_languages && <p className="text-xs text-red-600">{errText(errors.allowed_languages)}</p>}
            </fieldset>
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-1 text-sm font-medium text-slate-700">{f.kind === 'debugging' ? 'Code with the bug (per language)' : 'Starter code per language (optional)'}</legend>
              {starterLangs.map((l) => (
                <TextArea key={l.id} label={l.name} rows={4} className="font-mono" value={f.starter_code[String(l.id)] || ''}
                  onChange={(e) => set({ starter_code: { ...f.starter_code, [String(l.id)]: e.target.value } })} />
              ))}
              {errors.starter_code && <p className="text-xs text-red-600">{errText(errors.starter_code)}</p>}
            </fieldset>
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-1 text-sm font-medium text-slate-700">Test cases (at least one hidden)</legend>
              {f.test_cases.map((c, i) => (
                <div key={i} className="grid grid-cols-1 gap-2 rounded-md border border-slate-200 p-2 sm:grid-cols-[1fr_1fr_auto]">
                  <TextArea aria-label={`Case ${i + 1} input`} placeholder="input" rows={2} className="font-mono" value={c.input} onChange={(e) => setCase(i, { input: e.target.value })} />
                  <TextArea aria-label={`Case ${i + 1} expected output`} placeholder="expected output" rows={2} className="font-mono" value={c.expected_output} onChange={(e) => setCase(i, { expected_output: e.target.value })} />
                  <div className="flex flex-row items-center gap-2 sm:flex-col sm:items-start">
                    <label className="flex items-center gap-1 text-xs"><input type="checkbox" aria-label={`Case ${i + 1} hidden`} checked={c.is_hidden} onChange={(e) => setCase(i, { is_hidden: e.target.checked })} />Hidden</label>
                    <input type="number" min="1" aria-label={`Case ${i + 1} weight`} value={c.weight} onChange={(e) => setCase(i, { weight: e.target.value })} className="h-8 w-16 rounded border border-slate-300 px-1 text-xs" />
                    {f.test_cases.length > 1 && <button type="button" aria-label={`Remove case ${i + 1}`} className="text-slate-500" onClick={() => set({ test_cases: f.test_cases.filter((_, j) => j !== i) })}><i className="bi bi-trash" aria-hidden="true" /></button>}
                  </div>
                </div>
              ))}
              <Button variant="ghost" icon="bi-plus" className="self-start" onClick={() => set({ test_cases: [...f.test_cases, { input: '', expected_output: '', is_hidden: true, weight: 1 }] })}>Add test case</Button>
              {errors.test_cases && <p className="text-xs text-red-600">{errText(errors.test_cases)}</p>}
            </fieldset>
          </>
        )}
        {!isCode && <TagInput label="Rubric: what a good answer covers" value={rubric} onChange={setRubric} withRequired={false} error={errText(errors.rubric)} />}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <FormInput label="Order" type="number" min="1" value={f.order} onChange={(e) => set({ order: e.target.value })} />
          <FormInput label="Weight" type="number" min="1" value={f.weight} onChange={(e) => set({ weight: e.target.value })} />
          <FormInput label="Max score" type="number" min="1" value={f.max_score} onChange={(e) => set({ max_score: e.target.value })} />
          {isCode && <FormInput label="Time limit (s)" type="number" min="1" step="0.5" value={f.time_limit_s} onChange={(e) => set({ time_limit_s: e.target.value })} />}
          {isCode && <FormInput label="Memory (KB)" type="number" min="16000" step="1000" value={f.memory_limit_kb} onChange={(e) => set({ memory_limit_kb: e.target.value })} />}
        </div>
        {errors.non_field_errors && <p role="alert" className="text-sm text-red-700">{errText(errors.non_field_errors)}</p>}
      </div>
    </Modal>
  )
}
