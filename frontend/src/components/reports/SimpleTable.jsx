// Plain numbers table for chart cards (the "table view" of a chart). columns: [{ key, label, format? }]
export default function SimpleTable({ columns, rows, caption }) {
  return (
    <table className="min-w-full text-sm">
      {caption && <caption className="sr-only">{caption}</caption>}
      <thead>
        <tr className="border-b border-slate-200 text-left text-xs text-slate-500">
          {columns.map((c, i) => <th key={c.key} scope="col" className={`py-1.5 pr-3 font-medium ${i ? 'text-right' : ''}`}>{c.label}</th>)}
        </tr>
      </thead>
      <tbody>
        {rows.map((r, ri) => (
          <tr key={ri} className="border-b border-slate-100">
            {columns.map((c, i) => (
              <td key={c.key} className={`py-1.5 pr-3 ${i ? 'text-right tabular-nums' : 'text-slate-800'}`}>{c.format ? c.format(r[c.key], r) : (r[c.key] ?? '–')}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
