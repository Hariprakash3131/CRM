import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getProjectUploadUrl, runCode, submitTask } from '../../api/round2.js'
import { uploadBlob } from '../../api/aptitude.js'
import CodeEditor from './CodeEditor.jsx'
import RunResults from './RunResults.jsx'
import Button from '../ui/Button.jsx'
import ConfirmDialog from '../ui/ConfirmDialog.jsx'
import FileUpload from '../ui/FileUpload.jsx'
import Select from '../ui/Select.jsx'
import TextArea from '../ui/TextArea.jsx'
import { CODE_KINDS, PROJECT_TYPES, kindLabel, taskPath } from '../../config/round2.js'
import { loadDraft, saveDraft } from '../../round2/integrity.js'

// starter_code is stored per language: { "71": "def solve()..." }
const starterFor = (task, lang) => {
  const sc = task?.starter_code
  if (typeof sc === 'string') return sc
  return (sc && lang && sc[String(lang)]) || ''
}

const HEADINGS = { coding: 'Write the code', debugging: 'Find and fix the bug', realtime: 'Your answer', project: 'Your project' }

// One Round 2 task (code, debugging, written problem or project). Mounted once per task.
export default function TaskWorkspace({ id, taskId, test }) {
  const tasks = test.tasks || []
  const index = tasks.findIndex((t) => String(t.id) === String(taskId))
  const task = tasks[index]
  const draft = task ? loadDraft(id, task.id) : null
  const [language, setLanguage] = useState(() => draft?.language_id || task?.languages?.[0]?.id || 0)
  const [code, setCode] = useState(() => draft?.code ?? (CODE_KINDS.includes(task?.kind) ? starterFor(task, draft?.language_id || task?.languages?.[0]?.id) : ''))
  // switching language swaps in that language's starter code, unless the candidate wrote their own
  const changeLanguage = (next) => {
    if (!code.trim() || code === starterFor(task, language)) setCode(starterFor(task, next))
    setLanguage(next)
  }
  const [stdin, setStdin] = useState('')
  const [files, setFiles] = useState([])
  const [result, setResult] = useState(() => test.last_submit?.[taskId] || test.last_run?.[taskId] || null)
  const [busy, setBusy] = useState('')
  const [message, setMessage] = useState('')
  const [confirm, setConfirm] = useState(false)

  useEffect(() => {
    if (task) saveDraft(id, task.id, { language_id: language, code })
  }, [id, task, language, code])

  if (test.status !== 'in_progress') {
    return <p className="rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-700">This test is not running. <Link to={`/portal/round2/${id}`} className="text-indigo-700 underline">Back</Link></p>
  }
  if (!task) return <p role="alert" className="text-sm text-red-700">Task not found.</p>

  const isCode = CODE_KINDS.includes(task.kind)
  const lang = task.languages?.find((l) => l.id === Number(language))
  const go = async (name, fn) => {
    setBusy(name)
    setMessage('')
    try {
      setResult(await fn())
    } catch (err) {
      setMessage(err.message)
    } finally {
      setBusy('')
    }
  }
  const base = { attempt: Number(id), problem: task.id }
  const run = () => go('run', () => runCode({ ...base, language_id: Number(language), code, ...(stdin ? { stdin } : {}) }))
  const submit = () =>
    go('submit', async () => {
      if (task.kind === 'project') {
        if (!files[0]) throw new Error('Choose your project file first.')
        const type = Object.keys(PROJECT_TYPES).find((t) => files[0].name.toLowerCase().endsWith(PROJECT_TYPES[t]))
        if (!type) throw new Error('Upload a .zip, .pdf or .txt file.')
        const path = await uploadBlob(await getProjectUploadUrl(id, type), files[0])
        return submitTask({ ...base, file_path: path, code })
      }
      return submitTask({ ...base, language_id: isCode ? Number(language) : 0, code })
    })
  const prev = tasks[index - 1]
  const next = tasks[index + 1]

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <section className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
        <p className="text-xs text-slate-500">{kindLabel(task.kind)} · {task.max_score} points · task {index + 1} of {tasks.length}</p>
        <h1 className="text-lg font-semibold text-slate-900">{task.title}</h1>
        <div className="text-sm whitespace-pre-line text-slate-700">{task.statement}</div>
        {task.examples?.length > 0 && (
          <div className="flex flex-col gap-2">
            <h2 className="text-sm font-semibold text-slate-900">Examples</h2>
            {task.examples.map((e, i) => (
              <div key={i} className="grid grid-cols-2 gap-2 text-xs">
                <pre className="overflow-auto rounded bg-slate-100 p-2 whitespace-pre-wrap">{e.input}</pre>
                <pre className="overflow-auto rounded bg-slate-100 p-2 whitespace-pre-wrap">{e.expected_output}</pre>
              </div>
            ))}
            {task.hidden_cases > 0 && <p className="text-xs text-slate-500">Plus {task.hidden_cases} hidden test cases when you submit.</p>}
          </div>
        )}
        <nav className="mt-auto flex justify-between gap-2 pt-2 text-sm">
          {prev ? <Link to={taskPath(id, prev)} className="text-indigo-700 underline">← {prev.title}</Link> : <span />}
          {next ? <Link to={taskPath(id, next)} className="text-indigo-700 underline">{next.title} →</Link> : <Link to={`/portal/round2/${id}`} className="text-indigo-700 underline">All tasks</Link>}
        </nav>
      </section>

      <section className="flex min-w-0 flex-col gap-3">
        <h2 className="font-semibold text-slate-900">{HEADINGS[task.kind]}</h2>
        {isCode ? (
          <>
            <Select aria-label="Language" className="max-w-xs" value={String(language)} onChange={(e) => changeLanguage(Number(e.target.value))}
              options={task.languages.map((l) => ({ value: String(l.id), label: l.name }))} />
            <CodeEditor value={code} language={lang?.monaco || 'plaintext'} onChange={setCode} label={`Code for ${task.title}`} />
            <details className="text-sm">
              <summary className="cursor-pointer text-slate-600">Try your own input</summary>
              <TextArea aria-label="Custom input" rows={3} className="mt-2 font-mono" value={stdin} onChange={(e) => setStdin(e.target.value)} />
            </details>
          </>
        ) : (
          <>
            {task.kind === 'project' && (
              <FileUpload label="Project file" accept=".zip,.pdf,.txt" files={files} onChange={setFiles} hint="A .zip of your code, or a .pdf / .txt write-up" />
            )}
            <TextArea label={task.kind === 'project' ? 'Notes for the reviewer (optional)' : 'Write your answer'} rows={task.kind === 'project' ? 4 : 12}
              value={code} onChange={(e) => setCode(e.target.value)} />
          </>
        )}
        {message && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{message}</p>}
        <div className="flex flex-wrap gap-2">
          {isCode && <Button variant="secondary" icon="bi-play" busy={busy === 'run'} disabled={!!busy || !code.trim()} onClick={run}>Run</Button>}
          <Button icon="bi-check2-circle" busy={busy === 'submit'} disabled={!!busy || (task.kind === 'project' ? !files.length : !code.trim())} onClick={() => setConfirm(true)}>Submit</Button>
        </div>
        <RunResults result={result} />
      </section>
      <ConfirmDialog open={confirm} title="Submit this task?" confirmLabel="Submit"
        text={isCode ? 'Your code is scored on all test cases, including hidden ones. You can submit again; the last submission counts.' : 'Your answer is scored and reviewed by a person. You can submit again; the last submission counts.'}
        onConfirm={() => { setConfirm(false); submit() }} onClose={() => setConfirm(false)} />
    </div>
  )
}
