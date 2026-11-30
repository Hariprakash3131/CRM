// Lists for every module: a table from the sm breakpoint up, stacked cards on phones (375 px).
// columns: [{ key, label, render?(row), primary? }] — the primary column is the card title.
export default function DataTable({ columns, rows, rowKey = 'id', onRowClick, actions }) {
  const primary = columns.find((c) => c.primary) || columns[0]
  const cell = (col, row) => (col.render ? col.render(row) : (row[col.key] ?? '–'))
  return (
    <>
      <div className="hidden overflow-x-auto rounded-lg border border-slate-200 bg-white sm:block">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50">
            <tr>
              {columns.map((c) => (
                <th key={c.key} scope="col" className="px-4 py-2.5 text-left font-medium text-slate-600">
                  {c.label}
                </th>
              ))}
              {actions && <th className="px-4 py-2.5" aria-label="Actions" />}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((row) => (
              <tr
                key={row[rowKey]}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                className={onRowClick ? 'cursor-pointer hover:bg-slate-50' : ''}
              >
                {columns.map((c) => (
                  <td key={c.key} className="px-4 py-2.5 align-top text-slate-700">
                    {cell(c, row)}
                  </td>
                ))}
                {actions && (
                  <td className="px-4 py-2.5 text-right" onClick={(e) => e.stopPropagation()}>
                    {actions(row)}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="flex flex-col gap-2 sm:hidden">
        {rows.map((row) => (
          <li
            key={row[rowKey]}
            onClick={onRowClick ? () => onRowClick(row) : undefined}
            className="rounded-lg border border-slate-200 bg-white p-3"
          >
            <div className="font-medium text-slate-900">{cell(primary, row)}</div>
            <dl className="mt-2 grid grid-cols-1 gap-1 text-sm">
              {columns
                .filter((c) => c !== primary)
                .map((c) => (
                  <div key={c.key} className="flex justify-between gap-3">
                    <dt className="text-slate-500">{c.label}</dt>
                    <dd className="min-w-0 text-right break-words text-slate-700">{cell(c, row)}</dd>
                  </div>
                ))}
            </dl>
            {actions && (
              <div className="mt-3 flex flex-wrap gap-2" onClick={(e) => e.stopPropagation()}>
                {actions(row)}
              </div>
            )}
          </li>
        ))}
      </ul>
    </>
  )
}
