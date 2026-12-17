import api from './index'

const root = '/ai-subscriptions'
export const listAiAccounts = () => api.get(`${root}/accounts`)
export const createAiAccount = data => api.post(`${root}/accounts`, data)
export const updateAiAccount = (id, data) => api.put(`${root}/accounts/${id}`, data)
export const deleteAiAccount = (id, revision) => api.delete(`${root}/accounts/${id}`, { params: { revision } })
export const revealAiAccountPassword = id => api.get(`${root}/accounts/${id}/password`)
export const getAiAccountHistory = id => api.get(`${root}/accounts/${id}/history`)
export const listAiCharges = (start, end) => api.get(`${root}/charges`, { params: { start, end } })
export const recordExpectedAiCharges = data => api.post(`${root}/charges/expected`, data)
export const createAiBill = (accountId, data) => api.post(`${root}/accounts/${accountId}/bills`, data)
export const updateAiBill = (id, data) => api.put(`${root}/bills/${id}`, data)
export const deleteAiBill = id => api.delete(`${root}/bills/${id}`)
export const createAiPlanChange = (accountId, data) => api.post(`${root}/accounts/${accountId}/plan-changes`, data)
export const createAiBills = (accountId, items) => api.post(`${root}/accounts/${accountId}/bills/batch`, { items }, { timeout: 60000 })
export const createAiPlanChanges = (accountId, items, replace) => api.post(`${root}/accounts/${accountId}/plan-changes/batch`, { items, replace })
export const deleteAiPlanChange = id => api.delete(`${root}/plan-changes/${id}`)
