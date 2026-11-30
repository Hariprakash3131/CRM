// One labelled block of program input / output.
export default function OutputBox({ label, text, wide }) {
  return (
    <div className={wide ? 'sm:col-span-3' : ''}>
      <p className="text-slate-500">{label}</p>
      <pre className="max-h-32 overflow-auto rounded bg-slate-900 p-2 whitespace-pre-wrap text-slate-100">{text || ' '}</pre>
    </div>
  )
}
