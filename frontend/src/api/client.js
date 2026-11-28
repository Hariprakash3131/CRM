import axios from 'axios'

// The single Axios instance. Every module's API file (src/api/<module>.js) uses this.
// Auth (JWT header + refresh) is added in P1.
const client = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  timeout: 20000,
  headers: { 'Content-Type': 'application/json' },
})

export default client
