import { useId, useRef, useState } from 'react'

// File picker with drag and drop. `accept` like ".pdf,.docx"; size limit checked here only to
// help the user — the API checks type and size again.
export default function FileUpload({ label, accept, multiple, maxBytes, files, onChange, error, hint }) {
  const id = useId()
  const input = useRef(null)
  const [drag, setDrag] = useState(false)
  const [localError, setLocalError] = useState('')
  const pick = (list) => {
    const chosen = Array.from(list || [])
    const tooBig = maxBytes ? chosen.filter((f) => f.size > maxBytes) : []
    setLocalError(tooBig.length ? `${tooBig.map((f) => f.name).join(', ')}: too large` : '')
    const ok = chosen.filter((f) => !tooBig.includes(f))
    onChange(multiple ? [...(files || []), ...ok] : ok.slice(0, 1))
  }
  const errorText = localError || (Array.isArray(error) ? error.join(' ') : error)
  return (
    <div className="flex flex-col gap-1">
      {label && <label htmlFor={id} className="text-sm font-medium text-slate-700">{label}</label>}
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDrag(true)
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDrag(false)
          pick(e.dataTransfer.files)
        }}
        className={`flex flex-col items-center gap-2 rounded-lg border-2 border-dashed px-4 py-6 text-center text-sm ${
          drag ? 'border-indigo-500 bg-indigo-50' : errorText ? 'border-red-300' : 'border-slate-300 bg-white'
        }`}
      >
        <i className="bi bi-cloud-arrow-up text-2xl text-slate-400" aria-hidden="true" />
        <span className="text-slate-600">Drop {multiple ? 'files' : 'a file'} here or</span>
        <button type="button" onClick={() => input.current?.click()} className="min-h-10 rounded-md border border-slate-300 px-3 font-medium text-indigo-700 hover:bg-slate-50">
          Choose {multiple ? 'files' : 'a file'}
        </button>
        <input id={id} ref={input} type="file" accept={accept} multiple={multiple} className="sr-only" onChange={(e) => pick(e.target.files)} />
        {hint && <span className="text-xs text-slate-500">{hint}</span>}
      </div>
      {files?.length > 0 && (
        <ul className="flex flex-col gap-1 text-sm">
          {files.map((f, i) => (
            <li key={`${f.name}-${i}`} className="flex items-center justify-between gap-2 rounded-md bg-slate-100 px-3 py-1.5">
              <span className="truncate">{f.name}</span>
              <button type="button" aria-label={`Remove ${f.name}`} onClick={() => onChange(files.filter((_, j) => j !== i))} className="text-slate-500">
                <i className="bi bi-x" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}
      {errorText && <p className="text-xs text-red-600">{errorText}</p>}
    </div>
  )
}
