import { useState } from 'react'

// A chart with its title and a table view of the same numbers (accessibility, and the
// relief rule for the lower-contrast palette slots). `table` is the table element.
export default function ChartCard({ title, subtitle, children, table, actions }) {
  const [asTable, setAsTable] = useState(false)
  return (
    <section className="flex min-w-0 flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="font-semibold text-slate-900">{title}</h2>
          {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
        </div>
        <div className="flex items-center gap-2">
          {actions}
          {table && (
            <button type="button" onClick={() => setAsTable((v) => !v)} aria-pressed={asTable}
              className="min-h-9 rounded-md border border-slate-300 px-2.5 text-xs font-medium text-slate-600 hover:bg-slate-50">
              <i className={`bi ${asTable ? 'bi-bar-chart' : 'bi-table'} mr-1`} aria-hidden="true" />{asTable ? 'Show chart' : 'Show table'}
            </button>
          )}
        </div>
      </header>
      {asTable ? <div className="overflow-x-auto">{table}</div> : children}
    </section>
  )
}
