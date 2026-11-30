import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import * as api from '../../api/round2.js'
import * as storage from '../../api/aptitude.js'
import { watchRound2 } from '../../round2/integrity.js'
import renderWithAuth, { USERS, page } from '../../test/renderWithAuth.jsx'
import MyRound2Page from './MyRound2Page.jsx'
import Round2HomePage from './Round2HomePage.jsx'
import Round2Layout from './Round2Layout.jsx'
import Round2TaskPage from './Round2TaskPage.jsx'

vi.mock('../../api/round2.js', () => ({
  listMyRound2: vi.fn(), getMyRound2: vi.fn(), startRound2: vi.fn(), finishRound2: vi.fn(), logEvent: vi.fn(async () => ({})),
  getProjectUploadUrl: vi.fn(), runCode: vi.fn(), submitTask: vi.fn(),
}))
vi.mock('../../api/aptitude.js', () => ({ uploadBlob: vi.fn() }))
// jsdom cannot run Monaco; a textarea stands in for it
vi.mock('../../components/round2/CodeEditor.jsx', () => ({
  default: ({ value, onChange, label }) => <textarea aria-label={label} value={value} onChange={(e) => onChange(e.target.value)} />,
}))

const TASKS = [
  { id: 31, kind: 'coding', title: 'Sum two numbers', statement: 'Read a and b; print a + b.', order: 1, max_score: 10, starter_code: { 71: '# your code', 54: '// your code' }, languages: [{ id: 71, name: 'Python (3.8.1)', monaco: 'python' }, { id: 54, name: 'C++ (GCC 9.2.0)', monaco: 'cpp' }], examples: [{ input: '1 2', expected_output: '3' }], hidden_cases: 2 },
  { id: 32, kind: 'realtime', title: 'Design a rate limiter', statement: 'Explain your design.', order: 2, max_score: 10, starter_code: {}, languages: [], examples: [], hidden_cases: 0 },
  { id: 33, kind: 'project', title: 'Mini project', statement: 'Upload a zip.', order: 3, max_score: 10, starter_code: {}, languages: [], examples: [], hidden_cases: 0 },
]
const NOT_STARTED = { id: 7, title: 'Backend Round 2 (fictional)', status: 'not_started', duration_min: 60, seconds_left: null, tasks: [], last_run: {}, last_submit: {} }
const LIVE = { ...NOT_STARTED, status: 'in_progress', seconds_left: 3000, tasks: TASKS }

const visit = (route) =>
  renderWithAuth(
    <Routes>
      <Route path="/portal/round2/:id" element={<Round2Layout />}>
        <Route index element={<Round2HomePage />} />
        <Route path="code/:task" element={<Round2TaskPage />} />
        <Route path="problem/:task" element={<Round2TaskPage />} />
        <Route path="project/:task" element={<Round2TaskPage />} />
      </Route>
    </Routes>,
    { user: USERS.candidate, route },
  )

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
})

describe('MyRound2Page', () => {
  it('lists my Round 2 tests', async () => {
    api.listMyRound2.mockResolvedValue(page([{ id: 7, title: 'Backend Round 2 (fictional)', status: 'not_started' }]))
    renderWithAuth(<MyRound2Page />, { user: USERS.candidate })
    expect(await screen.findByRole('link', { name: /Backend Round 2/ })).toHaveAttribute('href', '/portal/round2/7')
  })
})

describe('Round 2 home', () => {
  it('starts the test and then lists the tasks', async () => {
    api.getMyRound2.mockResolvedValue(NOT_STARTED)
    api.startRound2.mockResolvedValue(LIVE)
    visit('/portal/round2/7')
    fireEvent.click(await screen.findByRole('button', { name: /Start the test/ }))
    await waitFor(() => expect(api.startRound2).toHaveBeenCalledWith('7'))
    expect(await screen.findByRole('link', { name: /Sum two numbers/ })).toHaveAttribute('href', '/portal/round2/7/code/31')
    expect(screen.getByRole('link', { name: /Design a rate limiter/ })).toHaveAttribute('href', '/portal/round2/7/problem/32')
    expect(screen.getByRole('timer')).toHaveTextContent('50:00')
  })

  it('finishes after confirmation', async () => {
    api.getMyRound2.mockResolvedValue({ ...LIVE, last_submit: { 31: { score: 10 } } })
    api.finishRound2.mockResolvedValue({ ...LIVE, status: 'submitted', tasks: [] })
    visit('/portal/round2/7')
    fireEvent.click(await screen.findByRole('button', { name: 'Finish the test' }))
    const d = screen.getByRole('dialog')
    expect(d).toHaveTextContent('You submitted 1 of 3 tasks.')
    fireEvent.click(within(d).getByRole('button', { name: 'Finish' }))
    expect(await screen.findByRole('heading', { name: 'Test submitted' })).toBeInTheDocument()
  })
})

describe('Round 2 task pages', () => {
  it('runs code on the examples, submits for scoring and keeps a draft', async () => {
    api.getMyRound2.mockResolvedValue(LIVE)
    api.runCode.mockResolvedValue({ id: 1, final: false, status: 'done', passed: 1, total: 1, score: null, error: '', results: [{ hidden: false, passed: true, verdict: 'ran', input: '1 2', expected: '3', stdout: '3', stderr: '' }] })
    api.submitTask.mockResolvedValue({ id: 2, final: true, status: 'done', passed: 2, total: 3, score: 6.67, error: '', results: [{ hidden: false, passed: true, verdict: 'ran', input: '1 2', expected: '3', stdout: '3' }, { hidden: true, passed: true, verdict: 'ran' }, { hidden: true, passed: false, verdict: 'ran' }] })
    visit('/portal/round2/7/code/31')
    const editor = await screen.findByLabelText('Code for Sum two numbers')
    expect(editor).toHaveValue('# your code')
    // starter code is per language; an untouched editor follows the language
    fireEvent.change(screen.getByLabelText('Language'), { target: { value: '54' } })
    expect(screen.getByLabelText('Code for Sum two numbers')).toHaveValue('// your code')
    fireEvent.change(screen.getByLabelText('Language'), { target: { value: '71' } })
    fireEvent.change(editor, { target: { value: 'a, b = map(int, input().split())\nprint(a + b)' } })
    fireEvent.click(screen.getByRole('button', { name: /Run/ }))
    await waitFor(() => expect(api.runCode).toHaveBeenCalledWith({ attempt: 7, problem: 31, language_id: 71, code: 'a, b = map(int, input().split())\nprint(a + b)' }))
    expect(await screen.findByText('Run: 1 of 1 test cases passed')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Submit/ }))
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Submit' }))
    expect(await screen.findByText(/Submitted: 2 of 3 test cases passed · score 6.67/)).toBeInTheDocument()
    expect(screen.getByText('Wrong answer')).toBeInTheDocument()
    expect(JSON.parse(localStorage.getItem('crm.r2.7.31')).code).toContain('print(a + b)')
  })

  it('submits a written answer for AI scoring', async () => {
    api.getMyRound2.mockResolvedValue(LIVE)
    api.submitTask.mockResolvedValue({ id: 3, final: true, status: 'done', passed: 0, total: 0, score: 7, error: '', results: [{ ai_score: 7, reason: 'Covers token bucket; misses distributed state.' }] })
    visit('/portal/round2/7/problem/32')
    fireEvent.change(await screen.findByLabelText('Write your answer'), { target: { value: 'Token bucket per user in Redis.' } })
    fireEvent.click(screen.getByRole('button', { name: /Submit/ }))
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Submit' }))
    await waitFor(() => expect(api.submitTask).toHaveBeenCalledWith({ attempt: 7, problem: 32, language_id: 0, code: 'Token bucket per user in Redis.' }))
    expect(await screen.findByText('Covers token bucket; misses distributed state.')).toBeInTheDocument()
  })

  it('uploads a project file and submits its path', async () => {
    api.getMyRound2.mockResolvedValue(LIVE)
    api.getProjectUploadUrl.mockResolvedValue({ url: '/api/v1/files/local/p/', method: 'PUT', headers: {}, path: 'companies/1/round2/7/abc.zip' })
    storage.uploadBlob.mockResolvedValue('companies/1/round2/7/abc.zip')
    api.submitTask.mockResolvedValue({ id: 4, final: true, status: 'done', passed: 0, total: 0, score: null, error: '', results: [] })
    visit('/portal/round2/7/project/33')
    fireEvent.change(await screen.findByLabelText('Project file'), { target: { files: [new File(['PK'], 'project.zip', { type: 'application/zip' })] } })
    fireEvent.click(screen.getByRole('button', { name: /Submit/ }))
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Submit' }))
    await waitFor(() => expect(api.getProjectUploadUrl).toHaveBeenCalledWith('7', 'application/zip'))
    expect(api.submitTask).toHaveBeenCalledWith({ attempt: 7, problem: 33, file_path: 'companies/1/round2/7/abc.zip', code: '' })
  })

  it('logs pastes and tab switches while the test runs', async () => {
    api.getMyRound2.mockResolvedValue(LIVE)
    visit('/portal/round2/7/code/31')
    await screen.findByLabelText('Code for Sum two numbers')
    const paste = new Event('paste', { bubbles: true })
    paste.clipboardData = { getData: () => 'x'.repeat(420) }
    document.dispatchEvent(paste)
    await waitFor(() => expect(api.logEvent).toHaveBeenCalledWith('7', 'paste', { chars: 420 }))
  })
})

describe('watchRound2', () => {
  it('counts a tab switch once even when blur and hidden both fire', () => {
    const events = []
    const stop = watchRound2((k) => events.push(k))
    window.dispatchEvent(new Event('blur'))
    Object.defineProperty(document, 'hidden', { configurable: true, value: true })
    document.dispatchEvent(new Event('visibilitychange'))
    Object.defineProperty(document, 'hidden', { configurable: true, value: false })
    stop()
    expect(events).toEqual(['tab_switch'])
  })
})
