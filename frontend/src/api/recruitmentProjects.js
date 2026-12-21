import api from './index'
import { clearIdempotencyKey, resetIdempotencyKey, resolveIdempotencyKey } from '@/utils/idempotency'
import { invalidateOptionCache } from '@/utils/optionCache'

const projectCreateState = { key: '', signature: '' }
export const resetRecruitmentProjectIdempotency = () => resetIdempotencyKey(projectCreateState)

const toCamelCase = (value) => value.replace(/_([a-z])/g, (_, letter) => letter.toUpperCase())
const toSnakeCase = (value) => value.replace(/[A-Z]/g, (letter) => `_${letter.toLowerCase()}`)

const convertKeys = (value, converter) => {
  if (Array.isArray(value)) return value.map((item) => convertKeys(item, converter))
  if (value && value.constructor === Object) {
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [converter(key), convertKeys(item, converter)]))
  }
  return value
}

const fromApi = (value) => convertKeys(value, toCamelCase)
const toApi = (value) => convertKeys(value, toSnakeCase)

export const getMonthlyOrderOptions = (id) => api.get(`/projects/recruitment/${id}/monthly-orders`)
export const generateMonthlyOrder = async (id, month, previous, specified = false) => {
  const result = await api.post(`/projects/recruitment/${id}/monthly-orders`, null, { params: { month, previous, specified } })
  invalidateOptionCache('source-projects:recruitment:')
  return fromApi(result)
}

export const adjustMonthlyOrder = async (id, month, previous) => {
  const result = await api.patch(`/projects/recruitment/${id}/monthly-orders`, null, { params: { month, previous } })
  invalidateOptionCache('source-projects:recruitment:')
  return fromApi(result)
}

export const getRecruitmentProjects = (params, config = {}) => (
  api.get('/projects/recruitment/', { ...config, params }).then(fromApi)
)
export const getRecruitmentProjectCount = (params, config = {}) => (
  api.get('/projects/recruitment/count', { ...config, params })
)
export const getRecruitmentProjectPage = (params, config = {}) => (
  api.get('/projects/recruitment/page', { ...config, params }).then(fromApi)
)
export const getRecruitmentProject = (id, config = {}) => api.get(`/projects/recruitment/${id}`, config).then(fromApi)
export const createRecruitmentProject = async (data, idempotencyKey) => {
  const { financeDraft, ...project } = data
  const payload = toApi(project)
  if (financeDraft) payload.finance_draft = financeDraft
  const key = resolveIdempotencyKey(projectCreateState, payload, idempotencyKey)
  const response = await api.post('/projects/recruitment/', payload, {
    headers: { 'X-Idempotency-Key': key },
  })
  clearIdempotencyKey(projectCreateState, key)
  invalidateOptionCache('source-projects:recruitment:')
  return fromApi(response)
}
export const updateRecruitmentProject = (id, data) => api.put(`/projects/recruitment/${id}`, toApi(data)).then((res) => {
  invalidateOptionCache('source-projects:recruitment:')
  return fromApi(res)
})
export const updateRecruitmentProjectTextField = (id, field, value, expectedUpdatedAt) => api.patch(`/projects/recruitment/${id}/text-field`, {
  field: toSnakeCase(field), value, expected_updated_at: expectedUpdatedAt,
}).then(fromApi)
export const patchRecruitmentProjectStatus = (id, projectStatus) => api.patch(`/projects/recruitment/${id}/status`, typeof projectStatus === 'string' ? {project_status:projectStatus} : toApi(projectStatus)).then(fromApi)
export const deleteRecruitmentProject = (id) => api.delete(`/projects/recruitment/${id}`).then((res) => {
  invalidateOptionCache('source-projects:recruitment:')
  return res
})
export const previewRecruitmentProjectName = (data) => api.post('/projects/recruitment/name-preview', toApi(data)).then(fromApi)

export const getRecruitmentProgress = (projectId) => api.get(`/projects/recruitment/${projectId}/progress`).then(fromApi)
export const createRecruitmentProgress = (projectId, data) => api.post(`/projects/recruitment/${projectId}/progress`, toApi(data)).then(fromApi)
export const updateRecruitmentProgress = (projectId, progressId, data) => api.put(`/projects/recruitment/${projectId}/progress/${progressId}`, toApi(data)).then(fromApi)

export const getRecruitmentCandidates = (projectId) => api.get(`/projects/recruitment/${projectId}/candidates`).then(fromApi)
export const createRecruitmentCandidate = (projectId, data) => api.post(`/projects/recruitment/${projectId}/candidates`, toApi(data)).then(fromApi)
export const updateRecruitmentCandidate = (candidateId, data) => api.put(`/projects/recruitment/candidate/${candidateId}`, toApi(data)).then(fromApi)
export const patchRecruitmentCandidate = (candidateId, data) => api.patch(`/projects/recruitment/candidate/${candidateId}`, toApi(data)).then(fromApi)
export const deleteRecruitmentCandidate = (candidateId) => api.delete(`/projects/recruitment/candidate/${candidateId}`)
export const getRecruitmentResumeSources = () => api.get('/projects/recruitment/resume-sources').then(fromApi)
export const createRecruitmentResumeSource = (label) => api.post('/projects/recruitment/resume-sources', { label }).then(fromApi)
export const createRecruitmentCandidateCommunication = (candidateId, data) => api.post(`/projects/recruitment/candidate/${candidateId}/communications`, toApi(data)).then(fromApi)
export const updateRecruitmentCandidateCommunication = (communicationId, data) => api.put(`/projects/recruitment/candidate/communication/${communicationId}`, toApi(data)).then(fromApi)
