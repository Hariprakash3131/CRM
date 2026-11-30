import { useId } from 'react'

export default function Select({ label, options, error, className = '', ...props }) {
  const id = useId()
  const errorText = Array.isArray(error) ? error.join(' ') : error
  return (
    <div className={`flex flex-col gap-1 ${className}`}>
      {label && (
        <label htmlFor={id} className="text-sm font-medium text-slate-700">
          {label}
        </label>
      )}
      <select
        id={id}
        className="min-h-10 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-indigo-500"
        {...props}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
      {errorText && <p className="text-xs text-red-600">{errorText}</p>}
    </div>
  )
}
