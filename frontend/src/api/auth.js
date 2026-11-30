import client from './client.js'
import { getTokens, setTokens, clearTokens } from './tokens.js'

export async function login({ email, password, company }) {
  const { data } = await client.post('/auth/login/', { email, password, company: company || '' })
  setTokens({ access: data.access, refresh: data.refresh })
  return data.user
}

export async function requestOtp({ company, email, userType }) {
  await client.post('/auth/otp/request/', { company, email, user_type: userType })
}

export async function verifyOtp({ company, email, userType, code }) {
  const { data } = await client.post('/auth/otp/verify/', {
    company,
    email,
    user_type: userType,
    code,
  })
  setTokens({ access: data.access, refresh: data.refresh })
  return data.user
}

export async function getMe() {
  const { data } = await client.get('/auth/me/')
  return data
}

export async function logout() {
  const refresh = getTokens()?.refresh
  try {
    if (refresh) await client.post('/auth/logout/', { refresh })
  } finally {
    clearTokens()
  }
}

export async function changePassword({ oldPassword, newPassword }) {
  await client.post('/auth/password/change/', {
    old_password: oldPassword,
    new_password: newPassword,
  })
}
