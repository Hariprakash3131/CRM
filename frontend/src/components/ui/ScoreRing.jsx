// A 0–100 score as a ring. Colour follows the default screening bands (brief §6.1):
// ≥60 shortlist, 40–59 recruiter review, <40 not qualified. The number is always shown as text.
export default function ScoreRing({ score, size = 72, label = 'Match' }) {
  const value = score == null ? null : Math.max(0, Math.min(100, Number(score)))
  const r = 15.9
  const stroke = value == null ? '#cbd5e1' : value >= 60 ? '#059669' : value >= 40 ? '#d97706' : '#dc2626'
  return (
    <div className="flex flex-col items-center gap-1" role="img" aria-label={`${label} ${value == null ? 'not scored' : `${Math.round(value)} out of 100`}`}>
      <svg width={size} height={size} viewBox="0 0 36 36" aria-hidden="true">
        <circle cx="18" cy="18" r={r} fill="none" stroke="#e2e8f0" strokeWidth="3.2" />
        {value != null && (
          <circle cx="18" cy="18" r={r} fill="none" stroke={stroke} strokeWidth="3.2" strokeLinecap="round"
            strokeDasharray={`${value} ${100 - value}`} strokeDashoffset="25" />
        )}
        <text x="18" y="21" textAnchor="middle" className="fill-slate-900" style={{ fontSize: '9px', fontWeight: 600 }}>
          {value == null ? '–' : Math.round(value)}
        </text>
      </svg>
      <span className="text-xs text-slate-500">{label}</span>
    </div>
  )
}
