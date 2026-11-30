import client from './client.js'

// M2 Jobs API (build guide Part D · M2). Lists: { count, next, previous, results }.
const get = async (url, params) => (await client.get(url, { params })).data
const post = async (url, body, config) => (await client.post(url, body, config)).data
const patch = async (url, body) => (await client.patch(url, body)).data

// staff: jobs + life cycle (the server owns the state machine)
export const listJobs = (params) => get('/jobs/', params)
export const getJob = (id) => get(`/jobs/${id}/`)
export const createJob = (body) => post('/jobs/', body)
export const updateJob = (id, body) => patch(`/jobs/${id}/`, body)
export const submitJob = (id) => post(`/jobs/${id}/submit/`)
export const approveJob = (id, comment = '') => post(`/jobs/${id}/approve/`, { comment })
export const rejectJob = (id, comment) => post(`/jobs/${id}/reject/`, { comment })
export const holdJob = (id, reason = '') => post(`/jobs/${id}/hold/`, { reason })
export const reopenJob = (id) => post(`/jobs/${id}/reopen/`)
export const closeJob = (id, reason, note = '') => post(`/jobs/${id}/close/`, { reason, note })

// applications + bulk CV upload
export const listApplications = (params) => get('/applications/', params)
export const listSources = () => get('/sources/', { page_size: 100 })
export async function bulkUpload(jobId, files, notifyCandidates = true) {
  const form = new FormData()
  form.append('job', jobId)
  form.append('notify_candidates', notifyCandidates ? 'true' : 'false')
  files.forEach((f) => form.append('files', f))
  return post('/applications/bulk-upload/', form, { headers: { 'Content-Type': 'multipart/form-data' } })
}
export const getBulkUpload = (id) => get(`/bulk-uploads/${id}/`)

// public career site (no login)
export const listPublicJobs = (company, params) => get(`/public/${company}/jobs/`, params)
export const getPublicJob = (company, slug) => get(`/public/${company}/jobs/${slug}/`)
export async function applyToJob(company, slug, fields) {
  const form = new FormData()
  Object.entries(fields).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') form.append(k, v)
  })
  return post(`/public/${company}/jobs/${slug}/apply/`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}
