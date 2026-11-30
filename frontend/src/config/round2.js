// Round 2 choices as the API defines them (apps/assessments/models.py).
export const TASK_KINDS = [
  { value: 'coding', label: 'Coding (auto test cases)', route: 'code' },
  { value: 'debugging', label: 'Debugging', route: 'debug' },
  { value: 'realtime', label: 'Real-time problem', route: 'problem' },
  { value: 'project', label: 'Small project task', route: 'project' },
]
export const CODE_KINDS = ['coding', 'debugging']
export const kindLabel = (k) => TASK_KINDS.find((x) => x.value === k)?.label || k
export const taskPath = (attemptId, task) => `/portal/round2/${attemptId}/${TASK_KINDS.find((k) => k.value === task.kind)?.route || 'code'}/${task.id}`

export const REVIEW_STATUSES = [
  { value: '', label: 'Any review status' },
  { value: 'pending', label: 'Pending review' },
  { value: 'pass', label: 'Passed by reviewer' },
  { value: 'fail', label: 'Failed by reviewer' },
  { value: 'not_required', label: 'Not required' },
]

export const PROJECT_TYPES = {
  'application/zip': '.zip',
  'application/pdf': '.pdf',
  'text/plain': '.txt',
}

// Judge0 verdicts (apps/assessments/judge0.py). "ran" means the code finished; the server
// then compares the output, so a ran case is "Correct" or "Wrong answer" by `passed`.
const VERDICT_TEXT = {
  time_limit: 'Time limit exceeded',
  compile_error: 'Compile error',
  runtime_error: 'Runtime error',
  internal_error: 'Code runner problem',
  exec_format_error: 'Code runner problem',
}
export const verdictText = (row) => {
  if (row.verdict === 'ran' || !row.verdict) {
    if (row.passed === true) return 'Correct'
    if (row.passed === false) return 'Wrong answer'
    return 'Ran'
  }
  return VERDICT_TEXT[row.verdict] || row.verdict
}

// Judge0 language names (apps/assessments/judge0.py). Some need cgroup v1 on the runner and are
// left out of /assessments/languages until it is set up; tasks may still list them.
export const LANGUAGE_NAMES = {
  71: 'Python', 54: 'C++', 50: 'C', 62: 'Java', 63: 'JavaScript', 74: 'TypeScript', 51: 'C#', 82: 'SQL',
}
