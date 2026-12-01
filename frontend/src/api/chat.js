import client from './client.js'

// Chatbot API. The widget works without a login: starting a chat returns a token that goes in
// the X-Chat-Token header. A signed-in candidate's JWT is still sent, so the bot knows them.
const tokenHeader = (token) => ({ headers: { 'X-Chat-Token': token } })

export const startChat = async ({ company, job, language = 'en', consent = false }) =>
  (await client.post('/chat/sessions/', { company, job: job || '', language, consent_data_use: consent })).data
export const chatMessages = async (id, token, after) =>
  (await client.get(`/chat/sessions/${id}/messages/`, { ...tokenHeader(token), params: after ? { after } : {} })).data
export const sendChat = async (id, token, text) =>
  (await client.post(`/chat/sessions/${id}/messages/`, { text }, tokenHeader(token))).data
export async function sendChatCv(id, token, file) {
  const form = new FormData()
  form.append('cv', file)
  return (await client.post(`/chat/sessions/${id}/messages/`, form, { headers: { 'X-Chat-Token': token, 'Content-Type': 'multipart/form-data' } })).data
}
export const setChatLanguage = async (id, token, language) =>
  (await client.post(`/chat/sessions/${id}/language/`, { language }, tokenHeader(token))).data

// staff: handover queue
export const listHandovers = async (params) => (await client.get('/chat/handovers/', { params })).data
export const getHandover = async (id) => (await client.get(`/chat/handovers/${id}/`)).data
export const takeHandover = async (id) => (await client.post(`/chat/handovers/${id}/take/`)).data
export const replyHandover = async (id, text) => (await client.post(`/chat/handovers/${id}/reply/`, { text })).data
export const releaseHandover = async (id) => (await client.post(`/chat/handovers/${id}/release/`)).data
