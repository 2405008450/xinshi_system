import api from './index'

export const getOffboardingPeopleOptions = (params = {}, config = {}) =>
  api.get('/offboarding/people-options', { params, ...config })

export const getOffboardingCases = (params = {}, config = {}) =>
  api.get('/offboarding/cases', { params, ...config })

export const getMyOffboarding = (config = {}) =>
  api.get('/offboarding/cases/my', config)

export const getOffboardingCaseDetail = (caseId, params = {}, config = {}) =>
  api.get(`/offboarding/cases/${caseId}`, { params, ...config })

export const createOffboardingCase = (data) =>
  api.post('/offboarding/cases', data)

export const updateOffboardingCase = (caseId, data) =>
  api.put(`/offboarding/cases/${caseId}`, data)

export const approveOffboardingCase = (caseId, data = {}) =>
  api.post(`/offboarding/cases/${caseId}/approve`, data)

export const rejectOffboardingCase = (caseId, data = {}) =>
  api.post(`/offboarding/cases/${caseId}/reject`, data)

export const cancelOffboardingCase = (caseId, data = {}) =>
  api.post(`/offboarding/cases/${caseId}/cancel`, data)

export const getOffboardingBusinessScan = (caseId) =>
  api.get(`/offboarding/cases/${caseId}/business-scan`)

export const transferOffboardingTasks = (caseId, data) =>
  api.post(`/offboarding/cases/${caseId}/transfer-tasks`, data)

export const transferOffboardingManagers = (caseId, data) =>
  api.post(`/offboarding/cases/${caseId}/transfer-managers`, data)

export const cleanOffboardingFutureShifts = (caseId, data = {}) =>
  api.post(`/offboarding/cases/${caseId}/clean-future-shifts`, data)

export const releaseOffboardingEmail = (caseId, data = {}) =>
  api.post(`/offboarding/cases/${caseId}/release-email`, data)

export const deactivateOffboardingAccount = (caseId, data = {}) =>
  api.post(`/offboarding/cases/${caseId}/deactivate-account`, data)

export const completeOffboardingCase = (caseId, data = {}) =>
  api.post(`/offboarding/cases/${caseId}/complete`, data)

export const addOffboardingChecklistItem = (caseId, data) =>
  api.post(`/offboarding/cases/${caseId}/checklist-items`, data)

export const batchCompleteOffboardingChecklistItems = (caseId, data = {}) =>
  api.post(`/offboarding/cases/${caseId}/checklist-items/complete-all`, data)

export const updateOffboardingChecklistItem = (itemId, data) =>
  api.patch(`/offboarding/checklist-items/${itemId}`, data)

export const getOffboardingTemplates = () =>
  api.get('/offboarding/templates')

export const createOffboardingTemplate = (data) =>
  api.post('/offboarding/templates', data)

export const updateOffboardingTemplate = (templateId, data) =>
  api.put(`/offboarding/templates/${templateId}`, data)

export const deleteOffboardingTemplate = (templateId) =>
  api.delete(`/offboarding/templates/${templateId}`)

export const uploadOffboardingAttachment = (caseId, formData) =>
  api.post(`/offboarding/cases/${caseId}/attachments`, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })

export const downloadOffboardingAttachmentUrl = (attachmentId) =>
  `/api/offboarding/attachments/${attachmentId}/download`

export const deleteOffboardingAttachment = (attachmentId) =>
  api.delete(`/offboarding/attachments/${attachmentId}`)
