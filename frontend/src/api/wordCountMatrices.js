import api from './index'

export const previewFolderSummary = (type, id, pagesOnly) =>
  api.get(`/word-count-matrices/${type}/${id}/folder-summary`, {params:{pages_only:pagesOnly}})

export const refreshFolderSummary = (type, id, pagesOnly, changes) =>
  api.post(`/word-count-matrices/${type}/${id}/folder-summary`, changes, {params:{pages_only:pagesOnly}})

export const getCertificateReviews = (entityType, entityId) =>
  api.get(`/word-count-matrices/${entityType}/${entityId}/certificate-reviews`)

export const getWordCountMatrix = (entityType, entityId, params = {}) =>
  api.get(`/word-count-matrices/${entityType}/${entityId}`, { params })

export const patchWordCountMatrix = (entityType, entityId, data, params = {}) =>
  api.patch(`/word-count-matrices/${entityType}/${entityId}`, data, { params })
