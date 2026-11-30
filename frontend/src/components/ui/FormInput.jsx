import { useId } from 'react'

export default function FormInput({ label, error, hint, className = '', ...props }) {
  const id = useId()
  const errorText = Array.isArray(error) ? error.join(' ') : error
  return (
    <div className={`flex flex-col gap-1 ${className}`}>
      {label && (
        <label htmlFor={id} className="text-sm font-medium text-slate-700">
          {label}
        </label>
      )}
      <input
        id={id}
        aria-invalid={Boolean(errorText)}
        className={`min-h-10 rounded-md border px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-indigo-500 ${
          errorText ? 'border-red-400' : 'border-slate-300'
        }`}
        {...props}
      />
      {hint && !errorText && <p className="text-xs text-slate-500">{hint}</p>}
      {errorText && <p className="text-xs text-red-600">{errorText}</p>}
    </div>
  )
}
