import client from './client.js'

// M5 Scheduling & AI interview API.
const get = async (url, params) => (await client.get(url, { params })).data
const post = async (url, body) => (await client.post(url, body)).data

// staff: calendar, availability, slots, interviews, scorecard, recordings
export const listInterviews = (params) => get('/interviews/', params)
export const rescheduleInterview = (id, slot, reason) => post(`/interviews/${id}/reschedule/`, { slot, reason })
export const markNoShow = (id) => post(`/interviews/${id}/no-show/`)
export const getScorecard = (id) => get(`/interviews/${id}/scorecard/`)
export const getRecording = (id) => get(`/recordings/${id}/`) // 5-minute link; the view is audit logged

export const listAvailability = (params) => get('/availability/', params)
export const addAvailability = (body) => post('/availability/', body)
export const removeAvailability = async (id) => (await client.delete(`/availability/${id}/`)).data

export const listSlots = (params) => get('/slots/', params)
export const generateSlots = (body) => post('/slots/generate/', body)
export const removeSlot = async (id) => (await client.delete(`/slots/${id}/`)).data

// candidate portal
export const listMyInterviews = (params) => get('/portal/interviews/', params)
export const listFreeSlots = (interview) => get('/portal/slots/', { interview })
export const bookSlot = (id, slot) => post(`/portal/interviews/${id}/book/`, { slot })
export const rescheduleOnce = (id, slot) => post(`/portal/interviews/${id}/reschedule/`, { slot })

// candidate: AI interview room
const ai = (id) => `/portal/ai-interview/${id}`
export const getAIState = (id) => get(`${ai(id)}/`)
export const startAI = (id, recordingConsent) => post(`${ai(id)}/start/`, { recording_consent: recordingConsent })
export const answerAI = (id, question, transcript, durationS) =>
  post(`${ai(id)}/answer/`, { question, transcript, duration_s: durationS })
export const finishAI = (id) => post(`${ai(id)}/finish/`)
export const getRecordingUploadUrl = (id, contentType) => post(`${ai(id)}/recording-url/`, { content_type: contentType })
export const saveRecording = (id, path, durationS, sizeBytes) =>
  post(`${ai(id)}/recording/`, { path, duration_s: durationS, size_bytes: sizeBytes })

// Azure Speech token for the browser (503 speech_unavailable when not configured)
export const getSpeechToken = () => get('/speech/token/')
