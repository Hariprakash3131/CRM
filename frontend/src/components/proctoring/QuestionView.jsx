// One question as the candidate sees it. Options are already in the shuffled order the
// server gave; answers are the displayed index (single), list of indexes (multi) or a number.
export default function QuestionView({ question, value, onChange, disabled }) {
  const name = `q-${question.id}`
  return (
    <fieldset disabled={disabled} className="flex flex-col gap-3">
      <legend className="mb-2 text-base font-medium whitespace-pre-line text-slate-900">
        <span className="mr-2 text-slate-500">Q{question.order}.</span>{question.text}
      </legend>
      {question.kind === 'numeric' ? (
        <input
          type="number"
          inputMode="decimal"
          aria-label="Your answer"
          defaultValue={value ?? ''}
          onBlur={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))}
          className="min-h-11 w-48 rounded-md border border-slate-300 px-3"
        />
      ) : (
        question.options.map((opt, i) => {
          const multi = question.kind === 'mcq_multi'
          const checked = multi ? (value || []).includes(i) : value === i
          return (
            <label key={i} className={`flex min-h-11 cursor-pointer items-start gap-3 rounded-md border p-3 text-sm ${checked ? 'border-indigo-500 bg-indigo-50' : 'border-slate-300 bg-white'}`}>
              <input
                type={multi ? 'checkbox' : 'radio'}
                name={name}
                className="mt-0.5"
                checked={checked}
                onChange={() => {
                  if (!multi) return onChange(i)
                  const set = new Set(value || [])
                  if (set.has(i)) set.delete(i)
                  else set.add(i)
                  return onChange([...set].sort((a, b) => a - b))
                }}
              />
              <span>{opt}</span>
            </label>
          )
        })
      )}
      {question.kind === 'mcq_multi' && <p className="text-xs text-slate-500">Choose all that apply.</p>}
    </fieldset>
  )
}
