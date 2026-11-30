// One company setting, drawn by the shape of its value (bool / number / text / list / map).
const LABELS = {
  'screening.weights': 'Screening weights (%)',
  'screening.cutoffs': 'Screening cutoffs (%)',
  'screening.blind_mode': 'Blind screening',
  'aptitude.pass_percent': 'Aptitude pass mark (%)',
  'proctoring.third_strike_action': 'Third violation',
  'proctoring.violation_points': 'Violation points',
  'round1.weights': 'Round 1 weights (%)',
  'round1.pass_percent': 'Round 1 pass mark (%)',
  'round2.pass_percent': 'Round 2 pass mark (%)',
  'interviews.reschedule_limit': 'Reschedules allowed',
  'offer.validity_days': 'Offer valid for (days)',
  'offer.reminder_day': 'Offer reminder on day',
  'retention.recording_days': 'Delete recordings after (days)',
  'clients.can_view_recordings': 'Clients may watch recordings',
  'reports.daily_summary_roles': 'Daily summary goes to roles',
}

const human = (key) => LABELS[key] || key.replace(/[._]/g, ' ')
const inputCls =
  'min-h-10 w-full rounded-md border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50'

export default function SettingField({ name, value, disabled, onChange }) {
  if (typeof value === 'boolean') {
    return (
      <label className="flex min-h-10 items-center justify-between gap-3 rounded-md border border-slate-200 px-3 py-2 text-sm">
        <span className="font-medium text-slate-700">{human(name)}</span>
        <input type="checkbox" checked={value} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      </label>
    )
  }
  if (name === 'proctoring.third_strike_action') {
    return (
      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium text-slate-700">{human(name)}</span>
        <select className={inputCls} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
          <option value="freeze">Freeze and send to review</option>
          <option value="terminate">Terminate the test</option>
        </select>
      </label>
    )
  }
  if (typeof value === 'number') {
    return (
      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium text-slate-700">{human(name)}</span>
        <input type="number" min="0" className={inputCls} value={value} disabled={disabled} onChange={(e) => onChange(Number(e.target.value))} />
      </label>
    )
  }
  if (Array.isArray(value)) {
    return (
      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium text-slate-700">{human(name)}</span>
        <input
          className={inputCls}
          value={value.join(', ')}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value.split(',').map((x) => x.trim()).filter(Boolean))}
        />
      </label>
    )
  }
  if (value && typeof value === 'object') {
    const total = Object.values(value).reduce((a, b) => a + Number(b || 0), 0)
    const isWeights = name.endsWith('.weights')
    return (
      <fieldset className="rounded-md border border-slate-200 p-3 text-sm md:col-span-2">
        <legend className="px-1 font-medium text-slate-700">
          {human(name)}
          {isWeights && <span className={`ml-2 text-xs ${total === 100 ? 'text-emerald-600' : 'text-red-600'}`}>total {total}</span>}
        </legend>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {Object.entries(value).map(([k, v]) => (
            <label key={k} className="flex flex-col gap-1">
              <span className="text-xs text-slate-500">{k.replace(/_/g, ' ')}</span>
              <input
                type="number"
                min="0"
                className={inputCls}
                value={v}
                disabled={disabled}
                onChange={(e) => onChange({ ...value, [k]: Number(e.target.value) })}
              />
            </label>
          ))}
        </div>
      </fieldset>
    )
  }
  return (
    <label className="flex flex-col gap-1 text-sm">
      <span className="font-medium text-slate-700">{human(name)}</span>
      <input className={inputCls} value={value ?? ''} disabled={disabled} onChange={(e) => onChange(e.target.value)} />
    </label>
  )
}
