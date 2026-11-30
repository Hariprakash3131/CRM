import { useId, useState } from 'react'

// Tags (e.g. job skills). Enter or comma adds; each tag can be marked required / nice to have.
// value: [{ name, required }]
export default function TagInput({ label, value, onChange, error, disabled, withRequired = true }) {
  const id = useId()
  const [text, setText] = useState('')
  const add = (raw = text) => {
    const name = raw.trim().replace(/,$/, '').trim()
    if (name && !value.some((t) => t.name.toLowerCase() === name.toLowerCase())) {
      onChange([...value, { name, required: true }])
    }
    setText('')
  }
  const errorText = Array.isArray(error) ? error.map((e) => (typeof e === 'string' ? e : JSON.stringify(e))).join(' ') : error
  return (
    <div className="flex flex-col gap-1">
      {label && <label htmlFor={id} className="text-sm font-medium text-slate-700">{label}</label>}
      <div className={`flex flex-wrap gap-2 rounded-md border bg-white p-2 ${errorText ? 'border-red-400' : 'border-slate-300'}`}>
        {value.map((tag) => (
          <span key={tag.name} className="flex items-center gap-1 rounded-full bg-indigo-50 py-1 pr-1 pl-3 text-sm text-indigo-800">
            {tag.name}
            {withRequired && (
              <button
                type="button"
                disabled={disabled}
                onClick={() => onChange(value.map((t) => (t === tag ? { ...t, required: !t.required } : t)))}
                className={`rounded-full px-2 text-xs ${tag.required ? 'bg-indigo-600 text-white' : 'bg-white text-slate-500'}`}
                title="Required or nice to have"
              >
                {tag.required ? 'must' : 'nice'}
              </button>
            )}
            <button
              type="button"
              disabled={disabled}
              aria-label={`Remove ${tag.name}`}
              onClick={() => onChange(value.filter((t) => t !== tag))}
              className="rounded-full px-1.5 text-slate-500 hover:bg-indigo-100"
            >
              <i className="bi bi-x" aria-hidden="true" />
            </button>
          </span>
        ))}
        <input
          id={id}
          disabled={disabled}
          value={text}
          onChange={(e) => (e.target.value.endsWith(',') ? add(e.target.value) : setText(e.target.value))}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              add()
            }
          }}
          onBlur={() => add()}
          placeholder="Type and press Enter"
          className="min-h-8 min-w-32 flex-1 text-sm outline-none"
        />
      </div>
      {errorText && <p className="text-xs text-red-600">{errorText}</p>}
    </div>
  )
}
