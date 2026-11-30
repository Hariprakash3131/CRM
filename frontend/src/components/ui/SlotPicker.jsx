import { dayLabel, isoDate, timeOf } from '../../config/interviews.js'

// Free slots grouped by day; one can be chosen. slots: [{ id, start_at, end_at }]
export default function SlotPicker({ slots, value, onChange }) {
  const days = []
  for (const s of [...slots].sort((a, b) => new Date(a.start_at) - new Date(b.start_at))) {
    const key = isoDate(new Date(s.start_at))
    let day = days.find((d) => d.key === key)
    if (!day) {
      day = { key, label: dayLabel(new Date(s.start_at)), slots: [] }
      days.push(day)
    }
    day.slots.push(s)
  }
  return (
    <div className="flex flex-col gap-4" role="radiogroup" aria-label="Free slots">
      {days.map((d) => (
        <section key={d.key}>
          <h3 className="mb-2 text-sm font-semibold text-slate-700">{d.label}</h3>
          <div className="grid grid-cols-3 gap-2 sm:grid-cols-5">
            {d.slots.map((s) => (
              <button key={s.id} type="button" role="radio" aria-checked={value === s.id}
                aria-label={`${d.label} ${timeOf(s.start_at)}`}
                onClick={() => onChange(s.id)}
                className={`min-h-11 rounded-md border text-sm font-medium ${value === s.id ? 'border-indigo-600 bg-indigo-600 text-white' : 'border-slate-300 bg-white text-slate-700 hover:border-indigo-400'}`}>
                {timeOf(s.start_at)}
              </button>
            ))}
          </div>
        </section>
      ))}
    </div>
  )
}
