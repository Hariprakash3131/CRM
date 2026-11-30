// Candidate / screening choices as the API defines them (common/statuses.py,
// apps/candidates). The server enforces every move; this only decides what to offer.

export const CANDIDATE_STATUSES = [
  'applied', 'profile_complete', 'screened', 'shortlisted', 'aptitude_invited', 'aptitude_passed',
  'round1_scheduled', 'round1_passed', 'round2_passed', 'client_approved', 'hr_interview', 'selected',
  'offer_sent', 'offer_accepted', 'joined', 'not_qualified', 'rejected', 'on_hold', 'withdrawn',
  'offer_declined', 'no_show', 'under_integrity_review',
]

// Statuses a person may set directly (StatusChangeSerializer.MANUAL_STATUSES).
export const MANUAL_STATUSES = [
  { value: 'rejected', label: 'Reject' },
  { value: 'on_hold', label: 'Put on hold' },
  { value: 'withdrawn', label: 'Mark withdrawn' },
]

export const SCREENING_DECISIONS = [
  { value: 'shortlisted', label: 'Shortlisted' },
  { value: 'recruiter_review', label: 'Recruiter review' },
  { value: 'not_qualified', label: 'Not qualified' },
]

// Mirrors services/screening.py: what can be screened again / have the AI decision overridden.
export const SCREENABLE = ['applied', 'profile_complete', 'screened']
export const OVERRIDABLE = ['screened', 'shortlisted', 'not_qualified']

// Shortlist board columns. `drop` = what dropping a card there asks the API to do:
//   { override: decision } -> screening override (needs screening.override)
//   { status }             -> manual status change (needs candidates.update)
export const BOARD_COLUMNS = [
  { key: 'new', label: 'New / screening', statuses: ['applied', 'profile_complete', 'screened'] },
  { key: 'shortlisted', label: 'Shortlisted', statuses: ['shortlisted'], drop: { override: 'shortlisted' } },
  { key: 'aptitude', label: 'Aptitude', statuses: ['aptitude_invited', 'aptitude_passed', 'under_integrity_review'] },
  { key: 'round1', label: 'Round 1', statuses: ['round1_scheduled', 'round1_passed'] },
  { key: 'round2', label: 'Round 2 / client', statuses: ['round2_passed', 'client_approved'] },
  { key: 'hr', label: 'HR', statuses: ['hr_interview', 'selected'] },
  { key: 'offer', label: 'Offer / joined', statuses: ['offer_sent', 'offer_accepted', 'joined'] },
  { key: 'on_hold', label: 'On hold', statuses: ['on_hold'], drop: { status: 'on_hold' } },
  { key: 'rejected', label: 'Rejected / closed', statuses: ['rejected', 'not_qualified', 'withdrawn', 'offer_declined', 'no_show'], drop: { status: 'rejected' } },
]

export const CV_FLAG_KINDS = {
  duplicate_text: 'Same text as another CV',
  impossible_dates: 'Impossible dates',
  overlapping_jobs: 'Overlapping jobs',
}

export const CV_FLAG_STATUSES = [
  { value: 'open', label: 'Open' },
  { value: 'confirmed', label: 'Confirmed' },
  { value: 'dismissed', label: 'Dismissed' },
  { value: '', label: 'All' },
]

export const MAX_COMPARE = 4

export const years = (months) => (months == null ? '–' : `${+(months / 12).toFixed(1)} yrs`)
export const rupees = (v) => (v == null || v === '' ? '–' : `₹${(Number(v) / 100000).toFixed(1)} L`)
export const shortDate = (v) =>
  v ? new Date(v).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : '–'
