// For the API's { count, next, previous, results } lists (25 per page by default).
export default function Pagination({ page, count, pageSize = 25, onPage }) {
  const pages = Math.max(1, Math.ceil(count / pageSize))
  if (pages <= 1) return null
  return (
    <nav aria-label="Pages" className="mt-4 flex items-center justify-between text-sm">
      <button
        type="button"
        disabled={page <= 1}
        onClick={() => onPage(page - 1)}
        className="min-h-10 rounded-md border border-slate-300 bg-white px-3 disabled:opacity-40"
      >
        <i className="bi bi-chevron-left" aria-hidden="true" /> Previous
      </button>
      <span className="text-slate-600">
        Page {page} of {pages}
      </span>
      <button
        type="button"
        disabled={page >= pages}
        onClick={() => onPage(page + 1)}
        className="min-h-10 rounded-md border border-slate-300 bg-white px-3 disabled:opacity-40"
      >
        Next <i className="bi bi-chevron-right" aria-hidden="true" />
      </button>
    </nav>
  )
}
