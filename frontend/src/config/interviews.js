// Interview choices as the API defines them (apps/interviews/models.py).
export const ROUNDS = [
  { value: 'round1', label: 'Round 1 – AI interview' },
  { value: 'round2', label: 'Round 2 – coding / practical' },
  { value: 'hr', label: 'HR interview' },
]
export const roundLabel = (r) => ROUNDS.find((x) => x.value === r)?.label || r

export const INTERVIEW_STATUSES = [
  { value: '', label: 'Any status' },
  { value: 'pending_slot', label: 'Waiting for slot' },
  { value: 'scheduled', label: 'Scheduled' },
  { value: 'rescheduled', label: 'Rescheduled' },
  { value: 'in_progress', label: 'In progress' },
  { value: 'completed', label: 'Completed' },
  { value: 'no_show', label: 'No-show' },
  { value: 'cancelled', label: 'Cancelled' },
]

export const BOOKED = ['scheduled', 'rescheduled']

// Scorecard dimensions in the brief's order (weights come from the API).
export const DIMENSIONS = [
  { key: 'technical', label: 'Technical' },
  { key: 'problem_solving', label: 'Problem solving' },
  { key: 'practical', label: 'Practical' },
  { key: 'communication', label: 'Communication' },
  { key: 'confidence', label: 'Confidence' },
]

// Speech in the browser. Azure voices when a token is available, the browser's own otherwise.
export const SPEECH = { language: 'en-IN', azureVoice: 'en-IN-NeerjaNeural' }

const pad = (n) => String(n).padStart(2, '0')
export const isoDate = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
export const startOfWeek = (d) => {
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate())
  x.setDate(x.getDate() - ((x.getDay() + 6) % 7)) // Monday
  return x
}
export const addDays = (d, n) => {
  const x = new Date(d)
  x.setDate(x.getDate() + n)
  return x
}
export const timeOf = (v) => new Date(v).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })
export const dayLabel = (d) => d.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })
export const dateTime = (v) =>
  v ? new Date(v).toLocaleString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '–'
