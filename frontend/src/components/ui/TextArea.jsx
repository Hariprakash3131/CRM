import { useId } from 'react'

export default function TextArea({ label, error, className = '', ...props }) {
  const id = useId()
  const errorText = Array.isArray(error) ? error.join(' ') : error
  return (
    <div className={`flex flex-col gap-1 ${className}`}>
      {label && (
        <label htmlFor={id} className="text-sm font-medium text-slate-700">
          {label}
        </label>
      )}
      <textarea
        id={id}
        className={`rounded-md border px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-indigo-500 ${
          errorText ? 'border-red-400' : 'border-slate-300'
        }`}
        {...props}
      />
      {errorText && <p className="text-xs text-red-600">{errorText}</p>}
    </div>
  )
}
