import api from './index'
import { clearIdempotencyKey, resolveIdempotencyKey } from '@/utils/idempotency'

const clientCreateState = { key: '', signature: '' }
const subClientCreateState = { key: '', signature: '' }

export const getClients = (params, config = {}) => {
  return api.get('/clients/', { ...config, params })
}

export const getClientCount = (params, config = {}) => {
  return api.get('/clients/count', { ...config, params })
}

export const getClientPage = (params, config = {}) => api.get('/clients/page', { ...config, params })
export const getClientOptions = (params = {}, config = {}) => api.get('/clients/options', { ...config, params })

export const getClient = (id, config = {}) => {
  return api.get(`/clients/${id}`, config)
}

export const getClientDuplicates = (params, signal) => api.get('/clients/duplicate-check', { params, signal })

const duplicateHeaders = confirmation => confirmation ? { 'X-Client-Duplicate-Confirmation': confirmation } : {}

export const getClientProjects = (id, config = {}) => api.get(`/clients/${id}/projects`, config)
export const getClientSplitReferences = (id, signal) => api.get(`/clients/${id}/split-references`, { signal })

export const createClient = async (data, confirmation) => {
  const key = resolveIdempotencyKey(clientCreateState, data)
  const response = await api.post('/clients/', data, {
    headers: { 'X-Idempotency-Key': key, ...duplicateHeaders(confirmation) },
  })
  clearIdempotencyKey(clientCreateState, key)
  return response
}

export const updateClient = (id, data, confirmation) => {
  return api.put(`/clients/${id}`, data, { headers: duplicateHeaders(confirmation) })
}

export const deleteClient = (id) => {
  return api.delete(`/clients/${id}`)
}

export const createSubClient = async (clientId, data) => {
  const key = resolveIdempotencyKey(subClientCreateState, { clientId, data })
  const response = await api.post(`/clients/${clientId}/sub_clients`, data, {
    headers: { 'X-Idempotency-Key': key },
  })
  clearIdempotencyKey(subClientCreateState, key)
  return response
}

export const updateSubClient = (subId, data) => {
  return api.put(`/clients/sub_clients/${subId}`, data)
}

export const deleteSubClient = (subId) => {
  return api.delete(`/clients/sub_clients/${subId}`)
}

export const getProjectManagerOptions = config => api.get("/clients/project-manager-options", config)
