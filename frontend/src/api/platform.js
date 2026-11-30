import client from './client.js'

// M1 Platform API (build guide Part D · M1). Lists are paginated: { count, next, previous, results }.
const get = async (url, params) => (await client.get(url, { params })).data
const post = async (url, body) => (await client.post(url, body)).data
const put = async (url, body) => (await client.put(url, body)).data
const patch = async (url, body) => (await client.patch(url, body)).data
const del = async (url) => (await client.delete(url)).data

// users, teams
export const listUsers = (params) => get('/users/', params)
export const createUser = (body) => post('/users/', body)
export const updateUser = (id, body) => patch(`/users/${id}/`, body)
export const deactivateUser = (id) => post(`/users/${id}/deactivate/`)
export const activateUser = (id) => post(`/users/${id}/activate/`)
export const getUserRoles = (id) => get(`/users/${id}/roles/`)
export const setUserRoles = (id, roleIds) => put(`/users/${id}/roles/`, { role_ids: roleIds })
export const listTeams = (params) => get('/teams/', { page_size: 100, ...params })

// roles, permissions
export const listRoles = (params) => get('/roles/', { page_size: 100, ...params })
export const createRole = (body) => post('/roles/', body)
export const deleteRole = (id) => del(`/roles/${id}/`)
export const listPermissions = () => get('/permissions/', { page_size: 100 })
export const getRolePermissions = (id) => get(`/roles/${id}/permissions/`)
export const setRolePermissions = (id, permissions) =>
  put(`/roles/${id}/permissions/`, { permissions })

// company + settings + subscription
export const getCompany = () => get('/company/')
export const updateCompany = (body) => patch('/company/', body)
export const getSettings = async () => (await get('/company/settings/')).settings
export const saveSettings = async (settings) => (await put('/company/settings/', { settings })).settings
export const getSubscription = () => get('/subscription/')
export const updateSubscription = (body) => put('/subscription/', body)

// messages
export const listTemplates = (params) => get('/message-templates/', params)
export const createTemplate = (body) => post('/message-templates/', body)
export const updateTemplate = (id, body) => patch(`/message-templates/${id}/`, body)
export const previewTemplate = (id, context) =>
  post(`/message-templates/${id}/preview/`, { context: context || {} })
export const listMessageLogs = (params) => get('/message-logs/', params)

// integrations
export const listIntegrations = () => get('/integrations/', { page_size: 100 })
export const createIntegration = (body) => post('/integrations/', body)
export const updateIntegration = (id, body) => patch(`/integrations/${id}/`, body)
export const testIntegration = (id) => post(`/integrations/${id}/test/`)

// audit, notifications
export const listAuditLogs = (params) => get('/audit-logs/', params)
export const listNotifications = (params) => get('/notifications/', params)
export const markNotificationRead = (id) => post(`/notifications/${id}/read/`)
export const markAllNotificationsRead = () => post('/notifications/read-all/')
