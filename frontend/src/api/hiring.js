import client from './client.js'

// M7 API: HR decision + Hire Confidence, client sharing, offers, onboarding, joining (staff);
// client portal; candidate offers + onboarding documents.
const get = async (url, params) => (await client.get(url, { params })).data
const post = async (url, body) => (await client.post(url, body)).data
const patch = async (url, body) => (await client.patch(url, body)).data

// staff: HR stage
export const getApplication = (id) => get(`/applications/${id}/`)
export const getHireConfidence = (candidateId, application, refresh = false) =>
  get(`/candidates/${candidateId}/hire-confidence/`, { application, refresh: refresh || undefined })
export const listHRFeedback = (application) => get('/hr-feedback/', { application })
export const saveHRFeedback = (body) => post('/hr-feedback/', body)
export const shareWithClient = (application, note = '') => post(`/applications/${application}/share/`, { note })
export const setMeetingLink = (interview, url) => post(`/interviews/${interview}/meeting-link/`, { url })

// staff: offers
export const listOfferTemplates = () => get('/offer-templates/', { page_size: 100 })
export const listOffers = (params) => get('/offers/', params)
export const getOffer = (id) => get(`/offers/${id}/`)
export const createOffer = (body) => post('/offers/', body)
export const updateOffer = (id, body) => patch(`/offers/${id}/`, body)
export const submitOffer = (id) => post(`/offers/${id}/submit/`)
export const approveOffer = (id) => post(`/offers/${id}/approve/`)
export const sendOffer = (id) => post(`/offers/${id}/send/`)
export const withdrawOffer = (id, reason) => post(`/offers/${id}/withdraw/`, { reason })
export const nextBest = (id) => get(`/offers/${id}/next-best/`)
export const offerPdf = (id) => get(`/offers/${id}/pdf/`)

// staff: onboarding + joining
export const listDocuments = (application) => get(`/onboarding/${application}/documents/`)
export const verifyDocument = (id, decision, reason = '') => post(`/onboarding/documents/${id}/verify/`, { decision, reason })
export const documentFile = (id) => get(`/onboarding/documents/${id}/file/`) // audit logged
export const listJoinings = (params) => get('/joinings/', params)
export const updateJoining = (id, body) => post(`/joinings/${id}/`, body)

// client portal
export const clientJobs = (params) => get('/client/jobs/', params)
export const clientDecideJob = (id, approve, comment = '') => post(`/client/jobs/${id}/approve/`, { approve, comment })
export const clientCandidates = (params) => get('/client/candidates/', params)
export const clientDecideCandidate = (shareId, decision, comment = '') =>
  post(`/client/candidates/${shareId}/decision/`, { decision, comment })
export const clientOffers = (params) => get('/client/offers/', params)
export const clientJobRequests = (params) => get('/client/job-requests/', params)
export const createJobRequest = (body) => post('/client/job-requests/', body)

// candidate portal
export const myOffers = (params) => get('/portal/offers/', params)
export const myOffer = (id) => get(`/portal/offers/${id}/`)
export const requestAcceptCode = (id) => post(`/portal/offers/${id}/code/`)
export const acceptOffer = (id, code) => post(`/portal/offers/${id}/accept/`, { code })
export const declineOffer = (id, reason) => post(`/portal/offers/${id}/decline/`, { reason })
export const myDocuments = () => get('/portal/onboarding/documents/')
export const documentUploadUrl = (id, contentType) => post(`/portal/onboarding/documents/${id}/upload-url/`, { content_type: contentType })
export const confirmDocument = (document, path, originalName) =>
  post('/portal/onboarding/documents/', { document, path, original_name: originalName })
