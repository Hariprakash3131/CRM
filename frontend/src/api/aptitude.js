import axios from 'axios'
import client from './client.js'

// M4 Aptitude & proctoring API. Staff calls use the JWT client; the candidate test pages
// use the invite token (no login): in the URL to open/precheck/consent/start, then in the
// X-Test-Token header for the attempt calls.
const get = async (url, params) => (await client.get(url, { params })).data
const post = async (url, body, config) => (await client.post(url, body, config)).data
const patch = async (url, body) => (await client.patch(url, body)).data

// staff: question bank
export const listQuestions = (params) => get('/questions/', params)
export const createQuestion = (body) => post('/questions/', body)
export const updateQuestion = (id, body) => patch(`/questions/${id}/`, body)
export const deleteQuestion = async (id) => (await client.delete(`/questions/${id}/`)).data
export async function importQuestions(file) {
  const form = new FormData()
  form.append('file', file)
  try {
    return await post('/questions/import/', form, { headers: { 'Content-Type': 'multipart/form-data' } })
  } catch (err) {
    // 400 with { created: 0, errors: [...] } means "nothing imported, here is why"
    if (err.raw?.errors) return err.raw
    throw err
  }
}

// staff: tests and invites
export const listTests = (params) => get('/tests/', params)
export const getTest = (id) => get(`/tests/${id}/`)
export const createTest = (body) => post('/tests/', body)
export const updateTest = (id, body) => patch(`/tests/${id}/`, body)
export const inviteToTest = (id, applications) => post(`/tests/${id}/invite/`, { applications })

// staff: attempts, report, review, evidence (clip views are audit logged by the API)
export const listAttempts = (params) => get('/attempts/', params)
export const getAttemptReport = (id) => get(`/attempts/${id}/report/`)
export const reviewAttempt = (id, decision, reason, resume = false) =>
  post(`/attempts/${id}/review/`, { decision, reason, resume })
export const getEvidenceUrl = async (id, violation, kind) =>
  absoluteUrl((await get(`/attempts/${id}/evidence/`, { violation, kind })).url)
export const listReviewQueue = (params) => get('/proctoring/review-queue/', params)

// candidate: test link (token in the path)
const tokenPath = (token) => `/portal/tests/${encodeURIComponent(token)}`
export const openTest = (token) => get(`${tokenPath(token)}/`)
export const sendPrecheck = (token, body) => post(`${tokenPath(token)}/precheck/`, body)
export const sendConsent = (token, rulesAccepted, recording) =>
  post(`${tokenPath(token)}/consent/`, { rules_accepted: rulesAccepted, recording })
export const startTest = (token) => post(`${tokenPath(token)}/start/`)

// candidate: attempt calls (token in a header)
const withToken = (token) => ({ headers: { 'X-Test-Token': token } })
export const getAttempt = async (id, token) => (await client.get(`/portal/attempts/${id}/`, withToken(token))).data
export const saveAnswer = (id, token, question, answer, timeMs) =>
  post(`/portal/attempts/${id}/answers/`, { question, answer, time_ms: timeMs }, withToken(token))
export const reportViolation = (id, token, kind, detail = {}) =>
  post(`/portal/attempts/${id}/violations/`, { kind, occurred_at: new Date().toISOString(), detail }, withToken(token))
export const getUploadUrl = (id, token, kind, contentType, violation) =>
  post(`/portal/attempts/${id}/clip-url/`, { kind, content_type: contentType, violation }, withToken(token))
export const submitTest = (id, token) => post(`/portal/attempts/${id}/submit/`, null, withToken(token))

// Upload a blob straight to storage (Azure SAS in production, signed local URL in dev).
export async function uploadBlob(target, blob) {
  await axios({ method: target.method || 'PUT', url: absoluteUrl(target.url), data: blob, headers: target.headers || {} })
  return target.path
}

// Dev storage answers with a path on the API host; production gives a full SAS URL.
export function absoluteUrl(url) {
  if (!url || /^https?:\/\//.test(url)) return url
  const base = client.defaults.baseURL || ''
  const origin = /^https?:\/\//.test(base) ? new URL(base).origin : window.location.origin
  return `${origin}${url}`
}
