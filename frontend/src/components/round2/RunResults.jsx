import Badge from '../ui/Badge.jsx'
import OutputBox from './OutputBox.jsx'
import { verdictText } from '../../config/round2.js'

// Results of a run or a submit. Hidden cases show only passed / not passed.
export default function RunResults({ result }) {
  if (!result) return null
  if (result.status !== 'done' && result.status !== 'error') {
    return <p className="text-sm text-slate-600">Running… ({result.status})</p>
  }
  if (result.error) return <p role="alert" className="rounded-md bg-amber-50 p-3 text-sm text-amber-900">{result.error}</p>
  const rows = result.results || []
  return (
    <div className="flex flex-col gap-2" aria-live="polite">
      <p className="text-sm font-medium text-slate-800">
        {result.final ? 'Submitted' : 'Run'}: {result.passed} of {result.total} test cases passed
        {result.score != null && ` · score ${result.score}`}
      </p>
      <ul className="flex flex-col gap-2">
        {rows.map((r, i) => (
          <li key={i} className="rounded-md border border-slate-200 bg-white p-2 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="font-medium">{r.hidden ? `Hidden case ${i + 1}` : r.custom ? 'Your input' : `Example ${i + 1}`}</span>
              <Badge tone={r.passed ? 'green' : r.passed === false ? 'red' : 'gray'}>{verdictText(r)}</Badge>
            </div>
            {!r.hidden && (
              <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-3">
                {r.input != null && <OutputBox label="Input" text={r.input} />}
                {r.expected != null && <OutputBox label="Expected" text={r.expected} />}
                <OutputBox label="Your output" text={r.stdout} />
                {r.stderr && <OutputBox label="Errors" text={r.stderr} wide />}
              </div>
            )}
            {r.reason && <p className="mt-1 text-slate-600">{r.reason}</p>}
          </li>
        ))}
      </ul>
    </div>
  )
}
