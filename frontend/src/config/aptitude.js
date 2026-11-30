// Aptitude choices as the API defines them (apps/aptitude/models.py).
export const DIFFICULTIES = [
  { value: 'easy', label: 'Easy' },
  { value: 'medium', label: 'Medium' },
  { value: 'hard', label: 'Hard' },
]

export const QUESTION_KINDS = [
  { value: 'mcq_single', label: 'Multiple choice (one answer)' },
  { value: 'mcq_multi', label: 'Multiple choice (several answers)' },
  { value: 'numeric', label: 'Numeric answer' },
]

export const REVIEW_STATUSES = [
  { value: '', label: 'Any review status' },
  { value: 'pending', label: 'Pending review' },
  { value: 'valid', label: 'Valid' },
  { value: 'malpractice', label: 'Malpractice' },
  { value: 'not_required', label: 'Not required' },
]

export const REVIEW_DECISIONS = [
  { value: 'valid', label: 'Valid: the test counts' },
  { value: 'malpractice', label: 'Malpractice' },
]

export const CSV_HELP =
  'Columns: topic, difficulty, kind, text, options (A|B|C), answer (B, or A|C, or 42~0.5 for numeric), marks, explanation. All rows import or none.'

export const letter = (i) => String.fromCharCode(65 + i)

export const formatMs = (ms) => {
  const s = Math.round((ms || 0) / 1000)
  return s >= 60 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${s}s`
}
