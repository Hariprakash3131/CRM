// Job choices as the API defines them (backend apps/jobs/models.py, common/statuses.py).
// Which buttons appear per status mirrors the server state machine; the API still decides.

export const JOB_STATUSES = [
  { value: '', label: 'All statuses' },
  { value: 'draft', label: 'Draft' },
  { value: 'pending_approval', label: 'Pending approval' },
  { value: 'open', label: 'Open' },
  { value: 'on_hold', label: 'On hold' },
  { value: 'closed', label: 'Closed' },
]

export const WORK_MODES = [
  { value: 'onsite', label: 'On-site' },
  { value: 'remote', label: 'Remote' },
  { value: 'hybrid', label: 'Hybrid' },
]

export const ROUND_TYPES = [
  { value: 'aptitude', label: 'Aptitude test', passMark: 50 },
  { value: 'ai_interview', label: 'Round 1 – AI interview', passMark: 60 },
  { value: 'round2', label: 'Round 2 – coding / practical', passMark: 60 },
  { value: 'client_review', label: 'Client review', passMark: null },
  { value: 'hr_interview', label: 'HR interview', passMark: null },
]

export const CLOSE_REASONS = [
  { value: 'filled', label: 'Filled' },
  { value: 'cancelled', label: 'Cancelled' },
]

// status -> [action, permission] the server accepts from that status
export const JOB_ACTIONS = {
  draft: [['edit', 'jobs.update'], ['submit', 'jobs.update'], ['close', 'jobs.update']],
  pending_approval: [['approve', 'jobs.approve'], ['reject', 'jobs.approve']],
  open: [['edit', 'jobs.update'], ['hold', 'jobs.update'], ['close', 'jobs.update'], ['bulk', 'candidates.create'], ['board', 'candidates.update']],
  on_hold: [['edit', 'jobs.update'], ['reopen', 'jobs.update'], ['close', 'jobs.update'], ['board', 'candidates.update']],
  closed: [['board', 'candidates.update']],
}

export const formatSalary = (min, max) => {
  const lakh = (v) => `₹${(v / 100000).toFixed(v % 100000 ? 1 : 0)} L`
  if (!min && !max) return '–'
  if (min && max) return `${lakh(min)} – ${lakh(max)} / yr`
  return `${lakh(min || max)} / yr`
}

export const formatExperience = (min, max) => {
  const yrs = (m) => +(m / 12).toFixed(1)
  if (max == null) return `${yrs(min || 0)}+ yrs`
  return `${yrs(min || 0)}–${yrs(max)} yrs`
}
