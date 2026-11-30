import client from './client.js'

// M3 Candidates & AI screening API. Lists: { count, next, previous, results }.
const get = async (url, params) => (await client.get(url, { params })).data
const post = async (url, body) => (await client.post(url, body)).data

// candidates (identity fields come back masked when blind mode hides them)
export const listCandidates = (params) => get('/candidates/', params)
export const getCandidate = (id) => get(`/candidates/${id}/`)
export const getTimeline = (id, params) => get(`/candidates/${id}/timeline/`, params)
export const getScreening = (id, params) => get(`/candidates/${id}/screening/`, params)
export const rescreen = (id, application) => post(`/candidates/${id}/rescreen/`, { application })
// manual moves the server allows: rejected / on_hold / withdrawn, always with a reason
export const changeStatus = (id, application, status, reason) =>
  post(`/candidates/${id}/status/`, { application, status, reason })
export const compareCandidates = (ids, job) =>
  get('/candidates/compare/', { ids: ids.join(','), job: job || undefined })

// AI screening results
export const overrideScreening = (resultId, decision, reason) =>
  post(`/screening-results/${resultId}/override/`, { decision, reason })

// fake / copied CV flags
export const listCvFlags = (params) => get('/cv-flags/', params)
export const reviewCvFlag = (id, status, reason) => post(`/cv-flags/${id}/review/`, { status, reason })

// talent pool
export const listTalentPool = (params) => get('/talent-pool/', params)
export const addToTalentPool = (candidate, tags = [], note = '') => post('/talent-pool/', { candidate, tags, note })
export const removeFromTalentPool = async (id) => (await client.delete(`/talent-pool/${id}/`)).data
