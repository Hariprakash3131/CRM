import { inr } from '../../config/hiring.js'

// Salary breakup rows (rupees per year). Must add up to the CTC; the API checks too.
// value: [{ name, amount }]
export default function BreakupEditor({ value, onChange, ctc, disabled, error }) {
  const total = value.reduce((s, r) => s + (Number(r.amount) || 0), 0)
  const set = (i, patch) => onChange(value.map((r, j) => (j === i ? { ...r, ...patch } : r)))
  const off = ctc && value.length > 0 && total !== Number(ctc)
  return (
    <fieldset disabled={disabled} className="flex min-w-0 flex-col gap-2">
      <legend className="mb-1 text-sm font-medium text-slate-700">Salary breakup (₹ per year, optional)</legend>
      {value.map((r, i) => (
        <div key={i} className="flex gap-2">
          <input aria-label={`Component ${i + 1}`} placeholder="Basic" value={r.name} onChange={(e) => set(i, { name: e.target.value })}
            className="min-h-10 min-w-0 flex-1 rounded-md border border-slate-300 px-3 text-sm" />
          <input aria-label={`Amount ${i + 1}`} type="number" min="0" value={r.amount} onChange={(e) => set(i, { amount: e.target.value })}
            className="min-h-10 w-28 min-w-0 shrink-0 rounded-md border border-slate-300 px-3 text-sm" />
          <button type="button" aria-label={`Remove component ${i + 1}`} onClick={() => onChange(value.filter((_, j) => j !== i))} className="px-2 text-slate-500"><i className="bi bi-trash" aria-hidden="true" /></button>
        </div>
      ))}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button type="button" onClick={() => onChange([...value, { name: '', amount: '' }])} className="min-h-10 text-sm text-indigo-700"><i className="bi bi-plus" aria-hidden="true" />Add component</button>
        {value.length > 0 && <span className={`text-sm ${off ? 'text-red-700' : 'text-emerald-700'}`}>Total {inr(total)}{off ? ` (CTC is ${inr(ctc)})` : ' ✓'}</span>}
      </div>
      {error && <p className="text-xs text-red-600">{[].concat(error).join(' ')}</p>}
    </fieldset>
  )
}
