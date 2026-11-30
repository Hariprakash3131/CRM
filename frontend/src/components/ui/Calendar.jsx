import { addDays, dayLabel, isoDate, timeOf } from '../../config/interviews.js'

const TONE = {
  blue: 'border-indigo-300 bg-indigo-50 text-indigo-900',
  green: 'border-emerald-300 bg-emerald-50 text-emerald-900',
  amber: 'border-amber-300 bg-amber-50 text-amber-900',
  red: 'border-red-300 bg-red-50 text-red-900',
  gray: 'border-slate-300 bg-slate-50 text-slate-700',
}

// Week calendar: 7 columns from md up, a list of days on phones.
// events: [{ id, start (ISO), title, subtitle?, tone? }]
export default function Calendar({ weekStart, events, onEventClick }) {
  const days = Array.from({ length: 7 }, (_, i) => addDays(weekStart, i))
  const today = isoDate(new Date())
  const byDay = (d) =>
    events
      .filter((e) => isoDate(new Date(e.start)) === isoDate(d))
      .sort((a, b) => new Date(a.start) - new Date(b.start))
  return (
    <div className="grid grid-cols-1 gap-2 md:grid-cols-7">
      {days.map((d) => {
        const list = byDay(d)
        const isToday = isoDate(d) === today
        return (
          <section key={isoDate(d)} aria-label={dayLabel(d)} className={`flex min-h-24 flex-col rounded-lg border bg-white p-2 ${isToday ? 'border-indigo-400' : 'border-slate-200'} ${list.length ? '' : 'max-md:hidden'}`}>
            <h3 className={`mb-2 text-xs font-semibold ${isToday ? 'text-indigo-700' : 'text-slate-600'}`}>{dayLabel(d)}{isToday ? ' · today' : ''}</h3>
            <ul className="flex flex-col gap-1.5">
              {list.map((e) => (
                <li key={e.id}>
                  <button type="button" onClick={() => onEventClick?.(e)}
                    className={`w-full rounded-md border px-2 py-1.5 text-left text-xs ${TONE[e.tone] || TONE.blue}`}>
                    <span className="block font-semibold">{timeOf(e.start)}</span>
                    <span className="block break-words">{e.title}</span>
                    {e.subtitle && <span className="block opacity-75">{e.subtitle}</span>}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )
      })}
    </div>
  )
}
