import { ROUND_TYPES } from '../../config/jobs.js'

// Pick the hiring rounds for a job, put them in order and set pass marks.
// value: [{ round_type, order, pass_mark, config }]
export default function RoundsEditor({ value, onChange, error, disabled }) {
  const renumber = (list) => list.map((r, i) => ({ ...r, order: i + 1 }))
  const active = (type) => value.find((r) => r.round_type === type)
  const toggle = (type) => {
    if (active(type)) return onChange(renumber(value.filter((r) => r.round_type !== type)))
    const def = ROUND_TYPES.find((t) => t.value === type)
    return onChange(renumber([...value, { round_type: type, order: 0, pass_mark: def.passMark, config: {} }]))
  }
  const move = (i, dir) => {
    const list = [...value]
    const j = i + dir
    if (j < 0 || j >= list.length) return
    ;[list[i], list[j]] = [list[j], list[i]]
    onChange(renumber(list))
  }
  const setMark = (type, mark) =>
    onChange(value.map((r) => (r.round_type === type ? { ...r, pass_mark: mark === '' ? null : Number(mark) } : r)))
  const label = (type) => ROUND_TYPES.find((t) => t.value === type)?.label || type
  const errorText = Array.isArray(error) ? error.map((e) => (typeof e === 'string' ? e : JSON.stringify(e))).join(' ') : error

  return (
    <fieldset className="flex flex-col gap-3" disabled={disabled}>
      <legend className="mb-1 text-sm font-medium text-slate-700">Hiring rounds</legend>
      <div className="flex flex-wrap gap-2">
        {ROUND_TYPES.map((t) => (
          <label key={t.value} className={`flex min-h-10 cursor-pointer items-center gap-2 rounded-md border px-3 text-sm ${active(t.value) ? 'border-indigo-500 bg-indigo-50' : 'border-slate-300 bg-white'}`}>
            <input type="checkbox" checked={Boolean(active(t.value))} onChange={() => toggle(t.value)} />
            {t.label}
          </label>
        ))}
      </div>
      {value.length > 0 && (
        <ol className="flex flex-col gap-2">
          {value.map((r, i) => (
            <li key={r.round_type} className="flex flex-wrap items-center gap-2 rounded-md border border-slate-200 bg-white p-2 text-sm">
              <span className="w-6 text-center font-semibold text-slate-500">{r.order}</span>
              <span className="min-w-0 flex-1">{label(r.round_type)}</span>
              {r.pass_mark !== null && r.pass_mark !== undefined ? (
                <label className="flex items-center gap-1 text-slate-600">
                  Pass %
                  <input
                    type="number"
                    min="0"
                    max="100"
                    aria-label={`Pass mark for ${label(r.round_type)}`}
                    value={r.pass_mark}
                    onChange={(e) => setMark(r.round_type, e.target.value)}
                    className="min-h-9 w-16 rounded border border-slate-300 px-2"
                  />
                </label>
              ) : (
                <span className="text-xs text-slate-500">decision by a person</span>
              )}
              <button type="button" aria-label={`Move ${label(r.round_type)} up`} onClick={() => move(i, -1)} className="min-h-9 rounded px-2 hover:bg-slate-100">
                <i className="bi bi-arrow-up" aria-hidden="true" />
              </button>
              <button type="button" aria-label={`Move ${label(r.round_type)} down`} onClick={() => move(i, 1)} className="min-h-9 rounded px-2 hover:bg-slate-100">
                <i className="bi bi-arrow-down" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ol>
      )}
      {errorText && <p className="text-xs text-red-600">{errorText}</p>}
    </fieldset>
  )
}
