import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import * as api from '../../api/round2.js'
import * as jobsApi from '../../api/jobs.js'
import App from '../../App.jsx'
import renderWithAuth, { USERS, page } from '../../test/renderWithAuth.jsx'
import AssessmentDetailPage from './AssessmentDetailPage.jsx'
import AssessmentLibraryPage from './AssessmentLibraryPage.jsx'
import Round2ListPage from './Round2ListPage.jsx'
import Round2ReportPage from './Round2ReportPage.jsx'

vi.mock('../../api/round2.js', () => ({
  listAssessments: vi.fn(), getAssessment: vi.fn(), createAssessment: vi.fn(), updateAssessment: vi.fn(), listLanguages: vi.fn(),
  listTasks: vi.fn(), createTask: vi.fn(), updateTask: vi.fn(), deleteTask: vi.fn(), listRound2: vi.fn(), assignRound2: vi.fn(),
  getRound2Report: vi.fn(), reviewRound2: vi.fn(), getPlagiarism: vi.fn(),
}))
vi.mock('../../api/jobs.js', () => ({ listJobs: vi.fn(), listApplications: vi.fn() }))
vi.mock('../../api/platform.js', () => ({
  listNotifications: vi.fn(async () => ({ count: 0, next: null, previous: null, results: [] })),
}))

const all = ['all']
const HR = {
  ...USERS.admin, id: 9, full_name: 'Hema HR Manager',
  permissions: { 'aptitude.read': all, 'aptitude.create': all, 'aptitude.update': all, 'aptitude.delete': all, 'interviews.read': all, 'interviews.create': all, 'interviews.update': all, 'jobs.read': all },
}
const READER = { ...USERS.recruiter, permissions: { 'aptitude.read': all } }

const ASSESSMENT = { id: 3, role: 'backend-developer', title: 'Backend Round 2 (fictional)', description: 'Two tasks.', duration_min: 60, pass_percent: 60, is_active: true, task_count: 1 }
const TASK = { id: 31, assessment: 3, kind: 'coding', title: 'Sum two numbers', statement: 'Read a and b.', starter_code: { 71: 'a, b = ...' }, allowed_languages: [71], order: 1, weight: 1, max_score: 10, time_limit_s: 2, memory_limit_kb: 128000, rubric: [], test_cases: [{ id: 1, input: '1 2', expected_output: '3', is_hidden: false, weight: 1, order: 1 }, { id: 2, input: '5 5', expected_output: '10', is_hidden: true, weight: 1, order: 2 }] }
const LANGS = [{ id: 71, name: 'Python (3.8.1)', monaco: 'python' }, { id: 54, name: 'C++ (GCC 9.2.0)', monaco: 'cpp' }]
const REPORT = {
  attempt: { id: 7, title: 'Backend Round 2 (fictional)', candidate: 180, candidate_name: 'Priya (fictional)', status: 'submitted', review_status: 'pending', review_reason: '', percent: '75.00', passed: true },
  report: {
    score: 75, passed: true, summary: 'Good.', ai_result: 3,
    details: {
      pass_percent: 60, flags: [{ kind: 'plagiarism', count: 1, max_similarity: 0.94 }, { kind: 'copy_paste', count: 4 }],
      tasks: [{ problem: 31, title: 'Sum two numbers', kind: 'coding', score: 7.5, max_score: 10, tests_passed: 3, tests_total: 4, submission: 50, language_id: 71, ai_reason: null }],
      evaluation: { summary: 'Solves the main task; misses an edge case.', strengths: ['Clean code'], risks: ['No input validation'], reason: 'Three of four cases pass.', evidence: ['Hidden case 4 failed (negative numbers).'] },
    },
  },
  submissions: [{ id: 50, problem: 31, language_id: 71, status: 'done', passed: 3, total: 4, score: 7.5, code: 'a, b = map(int, input().split())\nprint(a + b)', plagiarism_flagged: true }],
  events: [{ kind: 'paste', occurred_at: '2026-11-30T10:00:00Z', detail: { chars: 420 } }],
}

const at = (route, path, element, user = HR) =>
  renderWithAuth(<Routes><Route path={path} element={element} /><Route path="*" element={<p>moved</p>} /></Routes>, { user, route })

beforeEach(() => vi.clearAllMocks())

describe('AssessmentLibraryPage', () => {
  it('lists assessments, filters by role and creates one', async () => {
    api.listAssessments.mockResolvedValue(page([ASSESSMENT]))
    api.createAssessment.mockResolvedValue({ id: 4 })
    at('/app/assessments', '/app/assessments', <AssessmentLibraryPage />)
    expect((await screen.findAllByText('Backend Round 2 (fictional)')).length).toBeGreaterThan(0)
    fireEvent.change(screen.getByLabelText('Filter by role'), { target: { value: 'qa' } })
    await waitFor(() => expect(api.listAssessments).toHaveBeenLastCalledWith({ role: 'qa', page_size: 100 }))
    fireEvent.click(screen.getByRole('button', { name: /New assessment/ }))
    const d = screen.getByRole('dialog')
    fireEvent.change(within(d).getByLabelText('Role'), { target: { value: 'qa-engineer' } })
    fireEvent.change(within(d).getByLabelText('Title'), { target: { value: 'QA Round 2' } })
    fireEvent.click(within(d).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.createAssessment).toHaveBeenCalledWith(expect.objectContaining({ role: 'qa-engineer', title: 'QA Round 2', duration_min: 60, pass_percent: 60 })))
    expect(await screen.findByText('moved')).toBeInTheDocument()
  })

  it('hides create from a read-only user', async () => {
    api.listAssessments.mockResolvedValue(page([]))
    at('/app/assessments', '/app/assessments', <AssessmentLibraryPage />, READER)
    expect(await screen.findByText('No assessments')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /New assessment/ })).not.toBeInTheDocument()
  })
})

describe('AssessmentDetailPage', () => {
  it('shows tasks with hidden-case counts and adds a coding task with a hidden case', async () => {
    api.getAssessment.mockResolvedValue(ASSESSMENT)
    api.listTasks.mockResolvedValue(page([TASK]))
    api.listLanguages.mockResolvedValue(LANGS)
    api.createTask.mockResolvedValue({})
    at('/app/assessments/3', '/app/assessments/:id', <AssessmentDetailPage />)
    expect(await screen.findByText('1. Sum two numbers')).toBeInTheDocument()
    expect(await screen.findByText(/2 test cases \(1 hidden\) · Python/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Add task/ }))
    const d = screen.getByRole('dialog')
    fireEvent.change(within(d).getByLabelText('Title'), { target: { value: 'Reverse a string' } })
    fireEvent.change(within(d).getByLabelText('Case 1 input'), { target: { value: 'abc' } })
    fireEvent.change(within(d).getByLabelText('Case 1 expected output'), { target: { value: 'cba' } })
    fireEvent.click(within(d).getByRole('button', { name: /Add test case/ }))
    fireEvent.change(within(d).getByLabelText('Case 2 input'), { target: { value: 'xy' } })
    fireEvent.change(within(d).getByLabelText('Case 2 expected output'), { target: { value: 'yx' } })
    fireEvent.click(within(d).getByRole('checkbox', { name: 'Python (3.8.1)' }))
    fireEvent.change(within(d).getByRole('textbox', { name: 'Python (3.8.1)' }), { target: { value: 's = input()' } })
    fireEvent.click(within(d).getByRole('button', { name: 'Save task' }))
    await waitFor(() => expect(api.createTask).toHaveBeenCalledWith(expect.objectContaining({
      assessment: 3, kind: 'coding', title: 'Reverse a string', allowed_languages: [71], order: 2, rubric: [], starter_code: { 71: 's = input()' },
      test_cases: [
        { input: 'abc', expected_output: 'cba', is_hidden: false, weight: 1, order: 1 },
        { input: 'xy', expected_output: 'yx', is_hidden: true, weight: 1, order: 2 },
      ],
    })))
  })

  it('shows API field errors for a written task without a rubric', async () => {
    api.getAssessment.mockResolvedValue(ASSESSMENT)
    api.listTasks.mockResolvedValue(page([]))
    api.listLanguages.mockResolvedValue(LANGS)
    api.createTask.mockRejectedValue({ message: 'Check the form', fields: { rubric: ['List what a good answer covers.'] } })
    at('/app/assessments/3', '/app/assessments/:id', <AssessmentDetailPage />)
    fireEvent.click(await screen.findByRole('button', { name: /Add task/ }))
    const d = screen.getByRole('dialog')
    fireEvent.change(within(d).getByLabelText('Type'), { target: { value: 'realtime' } })
    fireEvent.change(within(d).getByLabelText('Title'), { target: { value: 'Design a rate limiter' } })
    fireEvent.click(within(d).getByRole('button', { name: 'Save task' }))
    expect(await within(d).findByText('List what a good answer covers.')).toBeInTheDocument()
    expect(api.createTask.mock.calls[0][0]).not.toHaveProperty('test_cases')
  })
})

describe('Round2ListPage', () => {
  it('lists attempts and assigns a test to a candidate who passed Round 1', async () => {
    api.listRound2.mockResolvedValue(page([{ ...REPORT.attempt }]))
    jobsApi.listJobs.mockResolvedValue(page([{ id: 22, title: 'Python Developer' }]))
    jobsApi.listApplications.mockResolvedValue(page([{ id: 501, candidate_name: 'Arjun (fictional)' }]))
    api.listAssessments.mockResolvedValue(page([ASSESSMENT, { ...ASSESSMENT, id: 5, title: 'Empty', task_count: 0 }]))
    api.assignRound2.mockResolvedValue({ id: 8 })
    renderWithAuth(<Round2ListPage />, { user: HR })
    expect((await screen.findAllByText('Priya (fictional)')).length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', { name: /Assign test/ }))
    const d = screen.getByRole('dialog')
    fireEvent.change(await within(d).findByLabelText('Job'), { target: { value: '22' } })
    await waitFor(() => expect(jobsApi.listApplications).toHaveBeenCalledWith({ job: '22', status: 'round1_passed', page_size: 100 }))
    fireEvent.change(await within(d).findByLabelText('Candidate (passed Round 1)'), { target: { value: '501' } })
    const assessmentSelect = within(d).getByLabelText('Assessment')
    expect(within(assessmentSelect).queryByText(/Empty/)).not.toBeInTheDocument()
    fireEvent.change(assessmentSelect, { target: { value: '3' } })
    fireEvent.click(within(d).getByRole('button', { name: 'Assign' }))
    await waitFor(() => expect(api.assignRound2).toHaveBeenCalledWith(501, 3))
  })
})

describe('Round2ReportPage', () => {
  it('shows the score, AI evaluation with evidence, flags, integrity log and similar code', async () => {
    api.getRound2Report.mockResolvedValue(REPORT)
    api.getPlagiarism.mockResolvedValue(page([{ id: 1, submission: 50, other_submission: 60, other_candidate: 190, similarity: '0.940', flagged: true, other_code: 'x, y = map(int, input().split())\nprint(x + y)' }]))
    at('/app/round2/7/report', '/app/round2/:id/report', <Round2ReportPage />)
    expect(await screen.findByRole('img', { name: 'Score % 75 out of 100' })).toBeInTheDocument()
    expect(screen.getByText('Solves the main task; misses an edge case.')).toBeInTheDocument()
    expect(screen.getByText('Hidden case 4 failed (negative numbers).')).toBeInTheDocument()
    expect(screen.getByText(/Similar to another candidate \(1\) · Many pastes \(4\)/)).toBeInTheDocument()
    expect(screen.getByText(/Paste \(420 characters\)/)).toBeInTheDocument()
    expect(screen.getByText('7.5 / 10')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Similar code/ }))
    expect(await screen.findByText('94% similar')).toBeInTheDocument()
    expect(api.getPlagiarism).toHaveBeenCalledWith(50)
  })

  it('decides a flagged test only with a reason', async () => {
    api.getRound2Report.mockResolvedValue(REPORT)
    api.reviewRound2.mockResolvedValue({})
    at('/app/round2/7/report', '/app/round2/:id/report', <Round2ReportPage />)
    fireEvent.click(await screen.findByRole('button', { name: /Decide/ }))
    const d = screen.getByRole('dialog')
    expect(within(d).getByRole('button', { name: 'Save decision' })).toBeDisabled()
    fireEvent.change(within(d).getByLabelText('Decision'), { target: { value: 'fail' } })
    fireEvent.change(within(d).getByLabelText('Reason (required)'), { target: { value: 'Code copied from another candidate' } })
    fireEvent.click(within(d).getByRole('button', { name: 'Save decision' }))
    await waitFor(() => expect(api.reviewRound2).toHaveBeenCalledWith('7', 'fail', 'Code copied from another candidate'))
  })

  it('says when the candidate has not finished', async () => {
    api.getRound2Report.mockResolvedValue({ ...REPORT, attempt: { ...REPORT.attempt, status: 'in_progress', review_status: 'not_required' }, report: null, submissions: [], events: [] })
    at('/app/round2/7/report', '/app/round2/:id/report', <Round2ReportPage />)
    expect(await screen.findByText('The candidate has not finished yet.')).toBeInTheDocument()
  })
})

describe('M6 route guards (full app)', () => {
  it('sends a user without interviews.read away from Round 2 results', async () => {
    renderWithAuth(<App />, { user: READER, route: '/app/round2' })
    expect(await screen.findByText(/Welcome, Ravi Recruiter/)).toBeInTheDocument()
  })

  it('sends a candidate who opens the assessment library to the candidate portal', async () => {
    renderWithAuth(<App />, { user: USERS.candidate, route: '/app/assessments' })
    expect(await screen.findByText(/Hello, Kavya Candidate/)).toBeInTheDocument()
  })

  it('keeps staff out of the candidate Round 2 pages', async () => {
    renderWithAuth(<App />, { user: HR, route: '/portal/round2/7' })
    expect(await screen.findByText(/Welcome, Hema HR Manager/)).toBeInTheDocument()
  })
})
