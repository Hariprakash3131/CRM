import client from './client.js'

// M6 Round 2 API. Staff: assessment library, tasks + test cases, assign, attempts, report,
// review, plagiarism. Candidate (portal login): state, start, run/submit (polled), events, finish.
const get = async (url, params) => (await client.get(url, { params })).data
const post = async (url, body) => (await client.post(url, body)).data
const patch = async (url, body) => (await client.patch(url, body)).data

// staff: library
export const listAssessments = (params) => get('/assessments/', params)
export const getAssessment = (id) => get(`/assessments/${id}/`)
export const createAssessment = (body) => post('/assessments/', body)
export const updateAssessment = (id, body) => patch(`/assessments/${id}/`, body)
export const listLanguages = () => get('/assessments/languages/')
export const listTasks = (assessment) => get('/coding-problems/', { assessment, page_size: 100 })
export const createTask = (body) => post('/coding-problems/', body)
export const updateTask = (id, body) => patch(`/coding-problems/${id}/`, body)
export const deleteTask = async (id) => (await client.delete(`/coding-problems/${id}/`)).data

// staff: attempts
export const listRound2 = (params) => get('/round2/', params)
export const assignRound2 = (application, assessment) => post('/round2/assign/', { application, assessment })
export const getRound2Report = (id) => get(`/round2/${id}/report/`)
export const reviewRound2 = (id, decision, reason) => post(`/round2/${id}/review/`, { decision, reason })
export const getPlagiarism = (submission) => get(`/submissions/${submission}/plagiarism/`)

// candidate
export const listMyRound2 = (params) => get('/portal/round2/', params)
export const getMyRound2 = (id) => get(`/portal/round2/${id}/`)
export const startRound2 = (id) => post(`/portal/round2/${id}/start/`)
export const finishRound2 = (id) => post(`/portal/round2/${id}/finish/`)
export const logEvent = (id, kind, detail = {}) =>
  post(`/portal/round2/${id}/events/`, { kind, occurred_at: new Date().toISOString(), detail })
export const getProjectUploadUrl = (id, contentType) => post(`/portal/round2/${id}/upload-url/`, { content_type: contentType })
export const getSubmission = (id) => get(`/portal/submissions/${id}/`)

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const DONE = ['done', 'error']

// Run (visible examples, not scored) or submit (all cases incl. hidden, scored). The API
// answers 202 and the code runner works in the background, so poll until it is done.
async function runOrSubmit(path, body, { every = 1000, tries = 60 } = {}) {
  let result = await post(path, body)
  for (let i = 0; i < tries && !DONE.includes(result.status); i += 1) {
    await sleep(every)
    result = await getSubmission(result.id)
  }
  return result
}
export const runCode = (body, opts) => runOrSubmit('/portal/submissions/run/', body, opts)
export const submitTask = (body, opts) => runOrSubmit('/portal/submissions/submit/', body, opts)
