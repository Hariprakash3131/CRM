const ICONS = {
  status_changed: 'bi-arrow-right-circle',
  screened: 'bi-robot',
  screening_override: 'bi-person-check',
  applied: 'bi-file-earmark-person',
  message: 'bi-envelope',
  note: 'bi-sticky',
}

const when = (v) =>
  new Date(v).toLocaleString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })

// Vertical event list. events: [{ id, kind, title, payload, actor_name, created_at }]
export default function Timeline({ events }) {
  return (
    <ol className="relative flex flex-col gap-4 border-l border-slate-200 pl-5">
      {events.map((ev) => (
        <li key={ev.id} className="relative">
          <span className="absolute top-0.5 -left-[29px] flex h-4 w-4 items-center justify-center rounded-full bg-white text-indigo-600">
            <i className={`bi ${ICONS[ev.kind] || 'bi-dot'}`} aria-hidden="true" />
          </span>
          <p className="text-sm font-medium text-slate-800">{ev.title}</p>
          {ev.payload?.reason && <p className="text-sm break-words text-slate-600">Reason: {ev.payload.reason}</p>}
          <p className="text-xs text-slate-500">
            {when(ev.created_at)}{ev.actor_name ? ` · ${ev.actor_name}` : ''}
          </p>
        </li>
      ))}
    </ol>
  )
}
