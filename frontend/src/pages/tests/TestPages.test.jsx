import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import * as api from '../../api/aptitude.js'
import * as media from '../../proctoring/media.js'
import TestLayout from '../../components/layout/TestLayout.jsx'
import renderWithAuth, { authValue } from '../../test/renderWithAuth.jsx'
import TestPrecheckPage from './TestPrecheckPage.jsx'
import TestRunPage from './TestRunPage.jsx'

vi.mock('../../api/aptitude.js', () => ({
  openTest: vi.fn(), sendPrecheck: vi.fn(), sendConsent: vi.fn(), startTest: vi.fn(), getUploadUrl: vi.fn(),
  uploadBlob: vi.fn(), saveAnswer: vi.fn(), submitTest: vi.fn(), reportViolation: vi.fn(),
}))
vi.mock('../../proctoring/media.js', async (orig) => ({
  ...(await orig()),
  getCameraAndMic: vi.fn(),
  getWholeScreen: vi.fn(),
  enterFullscreen: vi.fn(),
}))
vi.mock('../../proctoring/faceMatch.js', () => ({
  snapshot: vi.fn(() => ({})),
  compareFaces: vi.fn(async () => ({ score: 0.82 })),
  toJpeg: vi.fn(async () => new Blob(['jpg'], { type: 'image/jpeg' })),
}))
const proctor = { props: null }
vi.mock('../../proctoring/useProctoring.js', () => ({ default: (props) => { proctor.props = props } }))

const track = () => ({ readyState: 'live', stop: vi.fn(), addEventListener: vi.fn(), removeEventListener: vi.fn(), getSettings: () => ({}) })
const fakeStream = (audio = true) => {
  const v = track()
  const a = track()
  return { getTracks: () => (audio ? [v, a] : [v]), getVideoTracks: () => [v], getAudioTracks: () => (audio ? [a] : []) }
}

const STATE = {
  attempt_id: 5, test: 'General Aptitude (fictional)', duration_min: 30, question_count: 2, status: 'not_started',
  expires_at: '2026-12-03T10:00:00Z', precheck_passed: false, precheck_problems: ['Run the camera check first.'],
  consent_given: false, rules: ['Stay in full screen.', 'Violation 3: the test stops.'], deadline_at: null, seconds_left: null, questions: [],
}
const LIVE = {
  ...STATE, status: 'in_progress', precheck_passed: true, precheck_problems: [], consent_given: true, seconds_left: 1500,
  questions: [
    { id: 330, order: 1, kind: 'mcq_single', topic: 'quantitative', text: 'Train distance? (fictional)', options: ['423', '415'], marks: 1, answered: false },
    { id: 331, order: 2, kind: 'numeric', topic: 'quantitative', text: '6 x 7 = ?', options: [], marks: 1, answered: false },
  ],
}

const visit = (route) =>
  renderWithAuth(
    <Routes>
      <Route path="/portal/tests/:token" element={<TestLayout />}>
        <Route index element={<TestPrecheckPage />} />
        <Route path="run" element={<TestRunPage />} />
      </Route>
    </Routes>,
    { auth: authValue(null), route },
  )

async function turnOnDevices() {
  fireEvent.click(await screen.findByRole('button', { name: /Turn on/ }))
  fireEvent.click(await screen.findByRole('button', { name: /Share screen/ }))
  fireEvent.click(await screen.findByRole('button', { name: /Enter full screen/ }))
  await waitFor(() => expect(screen.queryByRole('button', { name: /Enter full screen/ })).not.toBeInTheDocument())
}

beforeEach(() => {
  vi.clearAllMocks()
  proctor.props = null
  Object.defineProperty(document, 'fullscreenElement', { configurable: true, value: null })
  media.getCameraAndMic.mockImplementation(async () => fakeStream(true))
  media.getWholeScreen.mockImplementation(async () => fakeStream(false))
  media.enterFullscreen.mockImplementation(async () => {
    Object.defineProperty(document, 'fullscreenElement', { configurable: true, value: document.body })
    document.dispatchEvent(new Event('fullscreenchange'))
  })
})

describe('TestPrecheckPage', () => {
  it('needs devices, ID photo, checks and consent before it starts', async () => {
    api.openTest.mockResolvedValue(STATE)
    api.getUploadUrl.mockResolvedValue({ url: '/api/v1/files/local/x/', method: 'PUT', headers: {}, path: 'companies/1/attempts/5/id_photo-a.jpeg' })
    api.uploadBlob.mockResolvedValue('companies/1/attempts/5/id_photo-a.jpeg')
    api.sendPrecheck.mockResolvedValue({ ...STATE, status: 'precheck', precheck_passed: true, precheck_problems: [] })
    api.sendConsent.mockResolvedValue({ ...STATE, status: 'precheck', precheck_passed: true, precheck_problems: [], consent_given: true })
    api.startTest.mockResolvedValue(LIVE)
    api.openTest.mockResolvedValueOnce(STATE).mockResolvedValue(LIVE)
    visit('/portal/tests/tok123')

    expect(await screen.findByRole('heading', { name: 'General Aptitude (fictional)' })).toBeInTheDocument()
    const start = screen.getByRole('button', { name: /Start the test/ })
    expect(start).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Save checks' })).toBeDisabled()

    await turnOnDevices()
    fireEvent.click(screen.getByRole('button', { name: /Take face photo/ }))
    fireEvent.click(screen.getByRole('button', { name: /Take ID photo/ }))
    expect(await screen.findByText('ID photo saved.')).toBeInTheDocument()
    expect(api.getUploadUrl).toHaveBeenCalledWith(5, 'tok123', 'id_photo', 'image/jpeg')

    fireEvent.click(screen.getByRole('button', { name: 'Save checks' }))
    await waitFor(() => expect(api.sendPrecheck).toHaveBeenCalledWith('tok123', {
      camera: true, microphone: true, screen_share: true, fullscreen: true,
      id_photo_path: 'companies/1/attempts/5/id_photo-a.jpeg', id_match_score: 0.82,
    }))
    expect(start).toBeDisabled()
    fireEvent.click(screen.getByLabelText(/accept the test rules/))
    fireEvent.click(screen.getByLabelText(/monitored/))
    fireEvent.click(screen.getByRole('button', { name: 'I agree' }))
    await waitFor(() => expect(api.sendConsent).toHaveBeenCalledWith('tok123', true, true))
    await waitFor(() => expect(start).toBeEnabled())
    fireEvent.click(start)
    await waitFor(() => expect(api.startTest).toHaveBeenCalledWith('tok123'))
    expect(await screen.findByText('Train distance? (fictional)')).toBeInTheDocument()
  }, 20000)

  it('explains an invalid link and a finished test', async () => {
    api.openTest.mockRejectedValueOnce({ status: 404, message: 'This test link is not valid.' })
    const { unmount } = visit('/portal/tests/bad')
    expect(await screen.findByRole('alert')).toHaveTextContent('This test link is not valid.')
    unmount()
    api.openTest.mockResolvedValueOnce({ ...STATE, status: 'frozen' })
    visit('/portal/tests/tok123')
    expect(await screen.findByText(/A recruiter will review it/)).toBeInTheDocument()
  })
})

describe('TestRunPage', () => {
  it('asks to turn devices back on, then saves answers and shows server warnings and the freeze', async () => {
    api.openTest.mockResolvedValue(LIVE)
    api.saveAnswer.mockResolvedValue({ saved: true })
    visit('/portal/tests/tok123/run')
    expect(await screen.findByText(/Turn your camera, screen share and full screen back on/)).toBeInTheDocument()
    expect(proctor.props.active).toBeFalsy()
    expect(screen.getByRole('timer')).toHaveTextContent('25:00')

    await turnOnDevices()
    await waitFor(() => expect(proctor.props.active).toBe(true))
    expect(proctor.props.attemptId).toBe(5)

    fireEvent.click(screen.getByLabelText('415'))
    await waitFor(() => expect(api.saveAnswer).toHaveBeenCalledWith(5, 'tok123', 330, 1, expect.any(Number)))
    expect(screen.getByText('1 of 2 answered')).toBeInTheDocument()

    act(() => proctor.props.onResult({ action: 'warning', strikes: 1, status: 'in_progress', kind: 'tab_switch' }))
    const warn = screen.getByRole('dialog', { name: 'Warning' })
    expect(within(warn).getByText('You left the test tab or window.')).toBeInTheDocument()
    expect(within(warn).getByText('Warning 1 of 3. Please follow the test rules.')).toBeInTheDocument()
    fireEvent.click(within(warn).getByRole('button', { name: 'I understand' }))

    act(() => proctor.props.onResult({ action: 'frozen', strikes: 3, status: 'frozen', kind: 'multiple_faces' }))
    expect(await screen.findByRole('heading', { name: 'Test stopped' })).toBeInTheDocument()
    expect(screen.getByText(/A recruiter will look at it before any decision/)).toBeInTheDocument()
  })

  it('submits after confirmation', async () => {
    api.openTest.mockResolvedValue(LIVE)
    api.submitTest.mockResolvedValue({ ...LIVE, status: 'submitted' })
    visit('/portal/tests/tok123/run')
    await turnOnDevices()
    fireEvent.click(screen.getAllByRole('button', { name: 'Submit test' })[0])
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Submit' }))
    await waitFor(() => expect(api.submitTest).toHaveBeenCalledWith(5, 'tok123'))
    expect(await screen.findByRole('heading', { name: 'Test submitted' })).toBeInTheDocument()
  })
})
