export default function EmptyState({ icon = 'bi-inbox', title, text, action }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-slate-300 bg-white px-4 py-10 text-center">
      <i className={`bi ${icon} text-3xl text-slate-400`} aria-hidden="true" />
      <p className="font-medium text-slate-700">{title}</p>
      {text && <p className="max-w-md text-sm text-slate-500">{text}</p>}
      {action}
    </div>
  )
}
