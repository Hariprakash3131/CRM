import client from './client.js'

// 503 still carries the check details, so accept it and let the page show "degraded".
export async function getHealth() {
  const response = await client.get('/health/', { validateStatus: (s) => s === 200 || s === 503 })
  return response.data
}
