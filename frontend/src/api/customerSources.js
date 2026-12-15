import api from './index'
export const getConsultationVolume = (params, config = {}) => api.get('/data-analysis/consultation-volume', { ...config, params })

const endpoint = clientId => clientId ? `/clients/${clientId}/sources` : '/data-analysis/customer-sources'
export const getCustomerSourceSummary = (clientId, params, config = {}) => api.get(endpoint(clientId), { ...config, params })
export const getCustomerSourceRecords = (clientId, params, config = {}) => api.get(`${endpoint(clientId)}/records`, { ...config, params })
