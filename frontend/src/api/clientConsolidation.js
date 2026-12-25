import api from './index'

const base = '/clients/consolidation'

export const compareClients = (client_ids, signal) =>
  api.post(base + '/compare', { client_ids }, { signal, skipDraftSubmit: true })

export const previewConsolidation = data =>
  api.post(base + '/preview', data, { skipDraftSubmit: true })

export const applyConsolidation = data => api.post(base + '/apply', data)

export const getConsolidationHistory = (params, signal) =>
  api.get(base + '/history', { params, signal })
