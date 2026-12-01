import client from './client.js'

// Dashboard / reports API (apps/analytics). Every endpoint takes the same filters:
// date_from, date_to (YYYY-MM-DD), job, recruiter, client, source. The server narrows the
// data to the caller's scope (recruiter: own applications; client: own jobs).
const get = async (url, params) => (await client.get(url, { params: clean(params) })).data
const clean = (p = {}) => Object.fromEntries(Object.entries(p).filter(([, v]) => v !== '' && v != null))

export const getOverview = (f) => get('/reports/overview/', f)
export const getFunnel = (f) => get('/reports/funnel/', f)
export const getTimeToHire = (f) => get('/reports/time-to-hire/', f)
export const getCostPerHire = (f) => get('/reports/cost-per-hire/', f)
export const getSources = (f) => get('/reports/sources/', f)
export const getRecruiters = (f) => get('/reports/recruiters/', f)
export const getIntegrity = (f) => get('/reports/integrity/', f)
export const getForecast = (f) => get('/reports/forecast/', f)
export const getDropOffRisk = (f) => get('/reports/drop-off-risk/', f)

// filter choices
export const listClients = () => get('/clients/', { page_size: 100 })
export const listSourcesForFilter = () => get('/sources/', { page_size: 100 })

// Excel / PDF export (audit logged on the server). Returns { blob, filename }.
export async function exportReport(name, filters, file = 'xlsx') {
  const res = await client.get(`/reports/${name}/export/`, { params: { ...clean(filters), file }, responseType: 'blob' })
  const disposition = res.headers?.['content-disposition'] || ''
  const filename = /filename="([^"]+)"/.exec(disposition)?.[1] || `${name}.${file}`
  return { blob: res.data, filename }
}
