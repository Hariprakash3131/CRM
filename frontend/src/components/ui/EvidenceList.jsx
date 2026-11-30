// The evidence behind an AI score (CLAUDE.md rule 3: no score without reason and evidence).
// Items are strings or { text|quote, source } objects.
export default function EvidenceList({ items, title = 'Evidence' }) {
  const list = (items || []).map((it) => (typeof it === 'string' ? { text: it } : { text: it.text || it.quote || JSON.stringify(it), source: it.source }))
  return (
    <div>
      <h4 className="mb-1 text-xs font-semibold tracking-wide text-slate-500 uppercase">{title}</h4>
      {list.length === 0 ? (
        <p className="text-sm text-amber-700">No evidence was recorded for this result.</p>
      ) : (
        <ul className="flex flex-col gap-1.5">
          {list.map((e, i) => (
            <li key={i} className="flex gap-2 rounded-md bg-slate-50 px-3 py-2 text-sm text-slate-700">
              <i className="bi bi-quote text-slate-400" aria-hidden="true" />
              <span className="min-w-0 break-words">
                {e.text}
                {e.source && <span className="ml-1 text-xs text-slate-500">({e.source})</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
