// Where the JWT pair lives. localStorage keeps the session across tabs and reloads; the API
// still checks every request (and the access token lives 30 minutes).
const KEY = 'crm.auth'

export function getTokens() {
  try {
    return JSON.parse(localStorage.getItem(KEY)) || null
  } catch {
    return null
  }
}

export function setTokens(tokens) {
  if (tokens) localStorage.setItem(KEY, JSON.stringify(tokens))
  else localStorage.removeItem(KEY)
}

export function clearTokens() {
  localStorage.removeItem(KEY)
}
