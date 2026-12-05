import api from './index'

export const getPendingConsultationReports = () => api.get('/consultations/work-report/pending')
export const getConsultationReportContext = id => api.get(`/consultations/${id}/work-report`)
export const saveConsultationReport = (id, data) => api.post(`/consultations/${id}/work-report`, data)

export const getConsultations = (params, config = {}) => {
  return api.get('/consultations/', { ...config, params })
}

export const getConsultationCount = (params, config = {}) => {
  return api.get('/consultations/count', { ...config, params })
}

export const getConsultationPage = (params, config = {}) => api.get('/consultations/page', { ...config, params })

export const getConsultation = (id) => {
  return api.get(`/consultations/${id}`)
}

export const createConsultation = (data, idempotencyKey) => {
  return api.post('/consultations/', data, {
    headers: idempotencyKey ? { 'X-Idempotency-Key': idempotencyKey } : undefined,
  })
}

export const updateConsultation = (id, data) => {
  return api.put(`/consultations/${id}`, data)
}

export const deleteConsultation = (id) => {
  return api.delete(`/consultations/${id}`)
}

export const createProjectFromConsultation = (id, projectName) => {
  return api.post(`/consultations/${id}/create-project`, { project_name: projectName })
}

export const updateConsultationTextField = (id, field, value, expectedUpdatedAt) => (
  api.patch(`/consultations/${id}/text-field`, {
    field, value, expected_updated_at: expectedUpdatedAt,
  })
)

export const updateConsultationIntakeTextField = (id, field, value, expectedUpdatedAt) => (
  api.patch(`/consultations/${id}/intake-text-field`, {
    field, value, expected_updated_at: expectedUpdatedAt,
  })
)

export const previewConfirmation = (data, config = {}) => {
  return api.post('/consultations/confirmation-preview', data, config)
}

export const createConfirmedConsultation = (consultation, confirmation, config = {}) => {
  // 文件夹建项包含多级子订单、工作量和会话落库，不能沿用普通查询的 10 秒超时。
  return api.post('/consultations/confirm', { consultation, confirmation }, { timeout: 180000, ...config })
}

export const updateConfirmedConsultation = (id, consultation, confirmation, config = {}) => {
  return api.post(`/consultations/${id}/confirm`, { consultation, confirmation }, { timeout: 180000, ...config })
}

export const getLinkableProjects = (params, config = {}) => {
  return api.get('/consultations/linkable-projects', { ...config, params })
}

export const linkExistingProject = (id, data) => {
  return api.post(`/consultations/${id}/link-project`, data)
}

export const unlinkExistingProject = (id) => {
  return api.delete(`/consultations/${id}/link-project`)
}

export const createAndLinkConsultation = (data, idempotencyKey) => {
  return api.post('/consultations/confirm-link', data, {
    headers: idempotencyKey ? { 'X-Idempotency-Key': idempotencyKey } : undefined,
  })
}

export const updateAndLinkConsultation = (id, data) => {
  return api.post(`/consultations/${id}/confirm-link`, data)
}

export const getProjectConsultationLink = (projectType, projectId, config = {}) => {
  return api.get(`/consultations/project-link/${projectType}/${projectId}`, config)
}

export const getLinkableConsultations = (params, config = {}) => {
  return api.get('/consultations/linkable-consultations', { ...config, params })
}

export const quickCreateConsultationForProject = (projectType, projectId, data) => {
  return api.post(`/consultations/project-link/${projectType}/${projectId}/quick-create`, data)
}

// 网络中断不代表事务失败；只读核对已落库的项目，绝不自动重发建项或消息。
export const findSavedConfirmation = async (id, code) => {
  if (id) return getConsultation(id)
  if (!code) return null
  const page = await getConsultationPage({ keyword: code, skip: 0, limit: 10 })
  return page?.items?.find(row => row.consultation_code === code) || null
}
