import axios from 'axios'
import { clearTokens, getTokens, setTokens } from './tokens.js'

// The single Axios instance. Every module's API file (src/api/<module>.js) uses this.
// - adds the JWT access token
// - on 401 "token expired" refreshes once (one shared refresh for parallel calls) and retries
// - turns every error into { status, code, message, fields } (the API's error format)
const client = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  timeout: 20000,
  headers: { 'Content-Type': 'application/json' },
})

client.interceptors.request.use((config) => {
  const tokens = getTokens()
  if (tokens?.access && !config.headers.Authorization) {
    config.headers.Authorization = `Bearer ${tokens.access}`
  }
  return config
})

let refreshing = null

async function refreshAccess() {
  const tokens = getTokens()
  if (!tokens?.refresh) throw new Error('no refresh token')
  const { data } = await axios.post(
    `${client.defaults.baseURL}/auth/refresh/`,
    { refresh: tokens.refresh },
    { headers: { 'Content-Type': 'application/json' } },
  )
  setTokens({ access: data.access, refresh: data.refresh || tokens.refresh })
  return data.access
}

export function toApiError(error) {
  const res = error?.response
  const body = res?.data && typeof res.data === 'object' ? res.data : {}
  return {
    status: res?.status ?? 0,
    code: body.code || (res ? 'error' : 'network_error'),
    message:
      body.message ||
      (res ? 'Something went wrong. Please try again.' : 'Cannot reach the server.'),
    fields: body.fields || {},
    raw: body,
  }
}

client.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config || {}
    const status = error.response?.status
    const isAuthCall = original.url?.includes('/auth/')
    if (status === 401 && !original._retried && !isAuthCall && getTokens()?.refresh) {
      original._retried = true
      try {
        refreshing = refreshing || refreshAccess()
        const access = await refreshing
        original.headers = { ...original.headers, Authorization: `Bearer ${access}` }
        return client(original)
      } catch {
        clearTokens()
        window.dispatchEvent(new Event('crm:logout'))
      } finally {
        refreshing = null
      }
    }
    return Promise.reject(toApiError(error))
  },
)

export default client

// Storage links: dev storage answers with a path on the API host, production with a full SAS URL.
export function absoluteUrl(url) {
  if (!url || /^https?:\/\//.test(url)) return url
  const base = client.defaults.baseURL || ''
  const origin = /^https?:\/\//.test(base) ? new URL(base).origin : window.location.origin
  return `${origin}${url}`
}
